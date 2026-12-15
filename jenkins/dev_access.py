"""Fail closed on DEV readiness after publication, without modifying release state."""
import base64
import datetime as dt
import http.client
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import time

from affected import APPS
from publish import require
from release_files import ancestors, atomic, inspect_path, locked
from release_manifest import JOB, REGISTRY, canonical, checksum, parse, validate, validate_plan
from release_state import Store, check_pair, read

DEV = "libraflow-dev"
KUBE = Path("/etc/libraflow/jenkins-kubeconfig.yaml")
HELPER = "/usr/local/sbin/libraflow-dev-jenkins-token"
EXEC = ["/usr/bin/sudo", "-n", "--", HELPER]
READY = "/usr/local/sbin/libraflow-dev-readiness"
IDENTITY = "system:serviceaccount:libraflow-dev:jenkins-deployer"
ENV = dict(PATH="/usr/local/bin:/usr/bin:/bin", HOME="/var/lib/jenkins",
           KUBECONFIG=str(KUBE), HELM_DRIVER="secret")


def eligible(plan, publishing):
    if not publishing or plan["deferred"]:
        return False
    validate_plan(plan)
    return plan["helm"] or bool(set(plan["build"]) & set(APPS))


def targets(candidate):
    validate(candidate)
    images = {name: dict(revision=e["sourceRevision"], manifest=e["manifestDigest"],
                         config=e["configDigest"])
              for name, e in candidate["components"].items() if "DEV" in e["eligibleEnvironments"]}
    require(images.keys() == set(APPS) and "loan-export" not in images, "Incorrect DEV inventory")
    return images


def accepted(state, reports, plan, build, revision):
    with locked(state, readonly=True):
        store = Store(state)
        pointer = store.check()
        folder = store.history(pointer["manifest"])
        candidate = read(folder / "release-manifest.json")
        require(pointer["revision"] == revision == candidate["candidateRevision"] == plan["head"]
                and candidate["jenkins"] == dict(job=JOB, build=build)
                and read(folder / "selection.json") == plan, "Release identity mismatch")
        check_pair(reports, candidate)
        return targets(candidate)


def run(argv, data=b"", timeout=30):
    return subprocess.run(argv, input=data, check=True, capture_output=True, timeout=timeout, env=ENV).stdout


def check_context(config, host):
    cluster, = config["clusters"]
    context, = config["contexts"]
    user, = config["users"]
    endpoint = cluster["cluster"]
    plugin = user["user"]["exec"]
    require(host == DEV == config["current-context"] == context["name"] == cluster["name"]
            and context["context"] == dict(namespace=DEV, cluster=DEV, user="jenkins-deployer")
            and endpoint["server"] == "https://127.0.0.1:6443"
            and set(endpoint) == {"server", "certificate-authority-data"}
            and user["name"] == "jenkins-deployer" and set(user["user"]) == {"exec"}
            and [plugin["command"], *plugin["args"]] == EXEC
            and plugin["apiVersion"] == "client.authentication.k8s.io/v1"
            and plugin["interactiveMode"] == "Never" and not plugin.get("env")
            and not plugin.get("provideClusterInfo"), "Unexpected DEV authentication context")


def credential(result, now):
    status = result["status"]
    expires = dt.datetime.fromisoformat(status["expirationTimestamp"])
    require(result["kind"] == "ExecCredential" and result["apiVersion"] == "client.authentication.k8s.io/v1"
            and dt.timedelta(minutes=5) < expires - now <= dt.timedelta(minutes=61)
            and isinstance(status["token"], str) and status["token"], "Missing or expired credential")
    return status["token"]


def permissions(can):
    for resource in ("deployments.apps", "statefulsets.apps", "services", "configmaps",
                     "persistentvolumeclaims", "ingresses.networking.k8s.io", "secrets"):
        for verb in ("get", "list", "watch", "create", "update", "patch", "delete"):
            require(can(DEV, resource, verb), "Required DEV permission denied")
    for resource in ("pods", "replicasets.apps", "events"):
        for verb in ("get", "list", "watch"):
            require(can(DEV, resource, verb), "Required readiness permission denied")
    for namespace in ("default", "kube-system", "kube-public", "kube-node-lease", "libraflow-prod"):
        require(not can(namespace, "deployments.apps", "create") and not can(namespace, "secrets", "get"),
                "Unexpected cross-namespace access")
    for verb in ("create", "update", "patch", "delete"):
        require(not can("", "clusterrolebindings.rbac.authorization.k8s.io", verb),
                "Unexpected cluster RBAC access")


def kubernetes(allow_failed=False):
    for path in (KUBE, Path(HELPER), Path(READY)):
        ancestors(path, 0)
        inspect_path(path, owner=0)
    args = ["/usr/local/bin/kubectl", "config", "view", "--minify"]
    config = parse(run(args + ["-o", "json"]))
    check_context(config, socket.gethostname())
    ca = run(args + ["--raw", "-o", "jsonpath={.clusters[0].cluster.certificate-authority-data}"])
    tls = ssl.create_default_context(cadata=base64.b64decode(ca, validate=True).decode())
    token = credential(parse(run(EXEC)), dt.datetime.now(dt.timezone.utc))
    conn = http.client.HTTPSConnection("127.0.0.1", 6443, timeout=10, context=tls)

    def review(group, kind, route, spec):
        api = group + ".k8s.io/v1"
        body = canonical(dict(apiVersion=api, kind=kind, spec=spec))
        conn.request("POST", "/apis/" + api + "/" + route, body,
                     {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        response = conn.getresponse()
        require(response.status in (200, 201), "Kubernetes review unavailable")
        return parse(response.read())["status"]

    def can(namespace, resource, verb):
        name, _, group = resource.partition(".")
        attrs = dict(namespace=namespace, resource=name, group=group, verb=verb)
        result = review("authorization", "SelfSubjectAccessReview", "selfsubjectaccessreviews",
                        dict(resourceAttributes=attrs))
        require(not result.get("evaluationError") and type(result["allowed"]) is bool,
                "Authorization review inconclusive")
        return result["allowed"]

    try:
        status = review("authentication", "SelfSubjectReview", "selfsubjectreviews", {})
        require(status["userInfo"]["username"] == IDENTITY, "Wrong ServiceAccount")
        permissions(can)
    finally:
        conn.close()
    releases = parse(run(["/usr/local/bin/helm", "history", "libraflow", "--namespace", DEV,
                          "--kube-context", DEV, "--max", "1", "-o", "json"]))
    require(len(releases) == 1 and (releases[0]["status"] == "deployed" or
            (allow_failed and releases[0]["status"] == "failed")), "Unexpected Helm state")


def ready(images, allow_failed=False):
    kubernetes(allow_failed=allow_failed)
    result = run(["/usr/bin/sudo", "-n", "--", READY], canonical(images), timeout=180)
    require(result == b"DEV node and five ECR digests ready\n", "DEV node or ECR denied")


def main():
    env = os.environ
    reports = Path("reports")
    plan = read(reports / "selection.json")
    if not eligible(plan, env["PUBLISH"] == "true"):
        require(sys.argv[1:] == ["--eligible"], "Ineligible preflight")
        print("skip")
        return
    require(env["JOB_NAME"] == JOB and env["REGISTRY"] == REGISTRY and env["PUBLISH"] == "true"
            and env.get("KUBECONFIG") == str(KUBE) and env.get("HELM_DRIVER", "secret") == "secret"
            and socket.gethostname() == DEV, "Unexpected DEV runtime")
    images = accepted(Path(ENV["HOME"]) / ".local/state" / JOB, reports, plan,
                      int(env["BUILD_NUMBER"]), env["REVISION"])
    if sys.argv[1:] == ["--eligible"]:
        print("eligible")
        return
    require(len(sys.argv) == 1, "Unexpected arguments")
    ready(images)
    candidate = read(reports / "release-manifest.json")
    atomic(reports / "dev-access.json", canonical(dict(build=int(env["BUILD_NUMBER"]),
           revision=env["REVISION"], manifest=checksum(candidate), verified=time.time())))
    print("DEV access ready for", env["REVISION"])


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("DEV preflight failed. Check release identity, Kubernetes access and node pull readiness.")
