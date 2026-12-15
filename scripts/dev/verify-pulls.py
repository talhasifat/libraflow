"""One-shot DEV operator check for the immutable Build 12 seed. Never invoked by Jenkins."""
import base64
import datetime as dt
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import time
import uuid

ANCHOR = "6ae192e8dc5bf255433af842d6a7c268a79509c19f96fbc8c8e152a9716f21a5"
NS = "libraflow-dev"
COMMANDS = {
    "frontend": (101, ["/usr/sbin/nginx", "-v"]),
    "book-service": (1000, ["/usr/local/bin/node", "--version"]),
    "user-service": (1000, ["/usr/local/bin/node", "--version"]),
    "loan-service": (10001, ["/opt/venv/bin/python", "-I", "-S", "--version"]),
    "notification-service": (10001, ["/opt/venv/bin/python", "-I", "-S", "--version"]),
}


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def pod(raw, name):
    check(hashlib.sha256(raw).hexdigest() == ANCHOR, "Untrusted seed")
    entries = json.loads(raw)["components"]
    check({k for k, e in entries.items() if "DEV" in e["eligibleEnvironments"]} == COMMANDS.keys(),
          "Unexpected DEV inventory")
    containers = []
    for service, (user, command) in COMMANDS.items():
        entry = entries[service]
        ref = "072262450408.dkr.ecr.us-east-2.amazonaws.com/trainee-30260-libraflow-ecr-" + service
        check(entry["imageRef"] == ref + "@" + entry["manifestDigest"] and
              entry["manifestDigest"] != entry["configDigest"], "Wrong image identity")
        containers.append(dict(name=service, image=entry["imageRef"], imagePullPolicy="Always",
                               command=command, args=[], resources=dict(limits=dict(cpu="200m", memory="96Mi")),
                               securityContext=dict(runAsNonRoot=True, runAsUser=user, runAsGroup=user,
                                                    readOnlyRootFilesystem=True, allowPrivilegeEscalation=False,
                                                    capabilities=dict(drop=["ALL"]))))
    return dict(apiVersion="v1", kind="Pod", metadata=dict(name=name, namespace=NS),
                spec=dict(containers=containers, restartPolicy="Never", activeDeadlineSeconds=360,
                          automountServiceAccountToken=False, enableServiceLinks=False,
                          securityContext=dict(seccompProfile=dict(type="RuntimeDefault"))))


def main(raw):
    check(socket.gethostname() == NS and os.geteuid() != 0, "Run as the approved DEV Jenkins account")
    name = "cd03-pull-" + uuid.uuid4().hex[:16]
    manifest = pod(raw, name)
    config = "/etc/libraflow/jenkins-kubeconfig.yaml"
    ca = subprocess.check_output(["/usr/local/bin/kubectl", "--kubeconfig", config, "config", "view",
                                  "--minify", "--raw", "-o", "jsonpath={.clusters[0].cluster.certificate-authority-data}"],
                                 stderr=subprocess.DEVNULL)
    tls = ssl.create_default_context(cadata=base64.b64decode(ca, validate=True).decode())
    token = json.loads(subprocess.check_output(["/usr/bin/sudo", "-n", "--",
                       "/usr/local/sbin/libraflow-dev-jenkins-token"], stderr=subprocess.DEVNULL))["status"]
    check(dt.datetime.fromisoformat(token["expirationTimestamp"]) >
          dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=8), "Short-lived token unavailable")
    endpoint = "/api/v1/namespaces/libraflow-dev/pods"

    def api(method, path, body=None):
        conn = http.client.HTTPSConnection("127.0.0.1", 6443, context=tls, timeout=15)
        try:
            conn.request(method, path, json.dumps(body) if body else None,
                         {"Content-Type": "application/json", "Authorization": "Bearer " + token["token"]})
            response = conn.getresponse()
            if response.status == 404 and method == "GET":
                return None
            check(response.status in (200, 201, 202), f"API {method} status {response.status}")
            return json.loads(response.read())
        finally:
            conn.close()

    me = api("POST", "/apis/authentication.k8s.io/v1/selfsubjectreviews",
             dict(apiVersion="authentication.k8s.io/v1", kind="SelfSubjectReview", spec={}))
    check(me["status"]["userInfo"]["username"] == "system:serviceaccount:libraflow-dev:jenkins-deployer",
          "Unexpected principal")
    path = endpoint + "/" + name
    default = api("GET", "/api/v1/namespaces/libraflow-dev/serviceaccounts/default")
    check(not default.get("imagePullSecrets"), "Unexpected default registry secret")
    created = api("POST", endpoint, manifest)
    uid = created["metadata"]["uid"]
    print("Temporary pull probe", name, "created", flush=True)
    try:
        check(not created["spec"].get("imagePullSecrets"), "Unexpected credential source")
        deadline = time.monotonic() + 380
        while time.monotonic() < deadline:
            result = api("GET", path)
            check(result["metadata"]["uid"] == uid, "Unexpected replacement")
            statuses = result["status"].get("containerStatuses", [])
            if result["status"]["phase"] in ("Succeeded", "Failed"):
                break
            if any(c["state"].get("waiting", {}).get("reason") in ("ImagePullBackOff", "ErrImagePull")
                   for c in statuses):
                raise RuntimeError("Kubelet could not pull a verified image")
            time.sleep(3)
        check(result["spec"].get("nodeName") == NS and len(statuses) == 5, "Incomplete probe")
        for c in statuses:
            expected = json.loads(raw)["components"][c["name"]]["manifestDigest"]
            actual = c.get("imageID", "").split("@")[-1]
            if actual != expected:
                print(c["name"], "runtime imageID differs, check CRI repoDigests", actual[:80])
            check(c["state"].get("terminated", {}).get("exitCode") == 0 and
                  c["imageID"].endswith(expected), "Image verification failed for " + c["name"])
            print(c["name"], expected, "kubelet verified, version command exited 0")
        check(result["status"]["phase"] == "Succeeded", "Check pod status")
    finally:
        api("DELETE", path, dict(apiVersion="v1", kind="DeleteOptions", preconditions=dict(uid=uid)))
        for _ in range(30):
            if api("GET", path) is None:
                print("Temporary probe removed, absence verified")
                break
            time.sleep(2)
        else:
            raise RuntimeError("Verify temporary pod cleanup")


if __name__ == "__main__":
    main(sys.stdin.buffer.read())
