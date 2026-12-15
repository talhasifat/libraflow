"""Serialized DEV delivery from accepted state, or the independently pinned first release."""
import argparse
import copy
import datetime as dt
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import time
import uuid

import yaml

import dev_access as dev
import dev_backup as db
import release_manifest as rm
import release_state as rs
from publish import require
from release_files import ancestors, atomic, inspect_path, locked, mkdir

NS = dev.DEV
RELEASE = "libraflow"
CHART = Path(rm.CHART)
REPORT = Path("reports/dev-deployment")
HOME = Path(dev.ENV["HOME"]) / ".local/state"
STATE = HOME / rm.JOB
DELIVERY = HOME / NS
STORES = ("postgres", "mongodb", "rabbitmq")
MIGRATE = {"user-service": ["./node_modules/.bin/prisma", "migrate", "deploy"],
           "loan-service": ["alembic", "upgrade", "head"]}
PORTS = {"user-service": 3001, "book-service": 3002, "loan-service": 3003, "notification-service": 3004}
BAD = {"ErrImageNeverPull", "ImagePullBackOff", "ErrImagePull", "CrashLoopBackOff",
       "CreateContainerConfigError", "CreateContainerError", "InvalidImageName"}
RETRY = re.compile("[0-9a-f]{64}")


def helm(*args, timeout=60):
    return dev.run(["/usr/local/bin/helm", *args, "--namespace", NS, "--kube-context", NS], timeout=timeout)


def kubectl(*args, timeout=40):
    return dev.run(["/usr/local/bin/kubectl", "--context", NS, "--namespace", NS, *args], timeout=timeout)


def get(kind, *args):
    return rm.parse(kubectl("get", kind, *args, "-o", "json"))


def tree_id(path):
    """Hash actual Helm input bytes using Git's tree ordering, including hidden files."""
    def oid(kind, raw):
        return hashlib.sha1(kind + b" " + str(len(raw)).encode() + b"\0" + raw).digest()
    rows = []
    for child in path.iterdir():
        info = child.lstat()
        name = child.name.encode()
        if stat.S_ISDIR(info.st_mode):
            rows.append((name + b"/", b"40000 " + name + b"\0" + tree_id(child)))
        else:
            require(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o111, "Unexpected chart file")
            rows.append((name, b"100644 " + name + b"\0" + oid(b"blob", child.read_bytes())))
    return oid(b"tree", b"".join(row for _, row in sorted(rows)))


def seed(folder):
    candidate = rs.read(folder / "release-manifest.json")
    receipt = rs.read(folder / "verification.json")
    require(rm.checksum(candidate) == rs.ANCHOR and rm.checksum(receipt) == rs.ANCHOR_RECEIPT
            and rm.generate(receipt, None) == candidate and candidate["candidateRevision"] == rm.SEED,
            "Untrusted initial candidate")
    rs.check_pair(folder, candidate)
    return candidate


def current(retry=None):
    with locked(STATE, readonly=True):
        store = rs.Store(STATE)
        pointer = store.check()
        folder = store.history(pointer["manifest"])
        candidate = rs.read(folder / "release-manifest.json")
        plan = rs.read(folder / "selection.json")
        require(dev.eligible(plan, True), "Ineligible accepted release")
        if retry:
            require(RETRY.fullmatch(retry) and pointer["manifest"] == retry, "Retry must match current release")
        else:
            require(os.environ["PUBLISH"] == "true" and os.environ["JOB_NAME"] == rm.JOB and
                    os.environ["REGISTRY"] == rm.REGISTRY and not Path("reports/deferred").exists()
                    and candidate["jenkins"]["build"] == int(os.environ["BUILD_NUMBER"])
                    and candidate["candidateRevision"] == pointer["revision"] == os.environ["REVISION"]
                    and plan == rs.read(Path("reports/selection.json")), "Unexpected publishing context")
            rs.check_pair(Path("reports"), candidate)
        db.migration_sources(candidate)
        return candidate


def values(candidate):
    images = dev.targets(candidate)
    applications = {name: dict(image=dict(repository=candidate["components"][name]["repository"],
                                           digest=images[name]["manifest"])) for name in sorted(images)}
    return dict(environment="dev", appImages=dict(registry=rm.REGISTRY, tag="", pullPolicy="IfNotPresent"),
                applications=applications, loanExport=dict(enabled=False), imagePullSecrets=[])


def objects(raw):
    result = {}
    for item in yaml.safe_load_all(raw):
        if item:
            key = (item["kind"], item["metadata"]["name"])
            require(key not in result and item["metadata"].get("namespace", NS) == NS,
                    "Duplicate or out-of-namespace object")
            require(not any(k.startswith("helm.sh/hook") for k in item["metadata"].get("annotations", {})),
                    "Unexpected hook")
            result[key] = item
    return result


def inventory():
    keys = set()
    for service in (*dev.APPS, *STORES):
        name = RELEASE + "-" + service
        keys.update({("ConfigMap", name + "-config"), ("Service", name)})
        if service in STORES:
            keys.update({("PersistentVolumeClaim", name + "-data"), ("StatefulSet", name),
                         ("Service", name + "-headless")})
        else:
            keys.add(("Deployment", name))
    return keys | {("Ingress", "libraflow-ingress")}


def reviewed(old, new, candidate):
    require(old.keys() == new.keys() == inventory(), "Unexpected chart inventory")
    expected = copy.deepcopy(old)
    changes = {}
    for name in dev.APPS:
        key = ("Deployment", RELEASE + "-" + name)
        spec = expected[key]["spec"]["template"]["spec"]
        main, = spec["containers"]
        init = spec.get("initContainers", [])
        require(main["name"] == name and len(init) == int(name in MIGRATE), "Unexpected pod template")
        if init:
            require(init[0]["name"] == "migrate" and init[0]["command"] == MIGRATE[name], "Migration changed")
        for container in [main, *init]:
            desired = candidate["components"][name]["imageRef"]
            if (container["image"], container["imagePullPolicy"]) != (desired, "IfNotPresent"):
                changes.setdefault(name, []).append(container["name"])
            container.update(image=desired, imagePullPolicy="IfNotPresent")
    require(expected == new, "Unreviewed Helm change outside application images and pull policy")
    return changes


def revision(allow_failed=False):
    row, = rm.parse(helm("history", RELEASE, "--max", "1", "-o", "json"))
    require(row["status"] == "deployed" or (allow_failed and row["status"] == "failed"),
            "Unsafe Helm status")
    return dict(revision=int(row["revision"]), status=row["status"])


def render(candidate, override):
    require(tree_id(CHART).hex() == candidate["chart"]["gitTree"], "Release chart mismatch")
    args = ["-f", str(CHART / "values-dev.yaml"), "-f", str(override)]
    helm("lint", str(CHART), *args)
    old = objects(helm("get", "manifest", RELEASE))
    new = objects(helm("template", RELEASE, str(CHART), "--is-upgrade", *args))
    changes = reviewed(old, new, candidate)
    return args, old, new, changes


def pod_spec(resource):
    return resource["spec"]["template"]["spec"]


def verify_subset(template, live):
    # API defaulting adds fields. Reject drift in all declared fields and container lists.
    if isinstance(template, dict):
        return isinstance(live, dict) and all(k in live and verify_subset(v, live[k]) for k, v in template.items())
    if isinstance(template, list):
        return (isinstance(live, list) and len(template) == len(live)
                and all(verify_subset(a, b) for a, b in zip(template, live)))
    return type(template) is type(live) and template == live


def snapshot():
    result = {"claims": {}, "stores": {}, "applications": {}, "pods": {}}
    for resource, target, names in (("pvc", "claims", STORES), ("sts", "stores", STORES),
                                    ("deployments", "applications", dev.APPS)):
        for obj in get(resource, "-l", "app.kubernetes.io/instance=libraflow")["items"]:
            name = obj["metadata"]["name"].removeprefix("libraflow-")
            if target == "claims":
                name = name.removesuffix("-data")
                require(obj["status"]["phase"] == "Bound", "Unbound claim")
                row = dict(uid=obj["metadata"]["uid"], pv=obj["spec"]["volumeName"], phase="Bound")
            else:
                row = dict(uid=obj["metadata"]["uid"], generation=obj["metadata"]["generation"],
                           ready=obj["status"].get("readyReplicas", 0), replicas=obj["spec"]["replicas"],
                           template=rm.checksum(obj["spec"]["template"]))
                if target == "stores":
                    require(row["ready"] == row["replicas"] == 1, "Store unavailable")
            result[target][name] = row
        require(result[target].keys() == set(names), "Unexpected workload inventory")
    for pod in pods():
        labels = pod["metadata"]["labels"]
        name = labels["app.kubernetes.io/component"]
        result["pods"].setdefault(name, []).append(pod["metadata"]["uid"])
    for uids in result["pods"].values():
        uids.sort()
    return result


def pods():
    return [p for p in get("pods", "-l", "app.kubernetes.io/instance=libraflow")["items"]
            if not p["metadata"].get("deletionTimestamp") and p["status"]["phase"] not in ("Failed", "Succeeded")]


def persistence(before, after, changed):
    require(before["claims"] == after["claims"] and before["stores"] == after["stores"],
            "Persistent resources changed")
    for name in (*STORES, *dev.APPS):
        if name not in changed:
            require(before["pods"].get(name) == after["pods"].get(name), "Unchanged pods replaced")
            if name in dev.APPS:
                require(before["applications"][name]["template"] == after["applications"][name]["template"],
                        "Unexpected template change")


def runtime(pod, entry):
    spec, status = pod["spec"], pod["status"]
    name = pod["metadata"]["labels"]["app.kubernetes.io/component"]
    require(status["phase"] == "Running" and spec["nodeName"] == NS, "Unexpected runtime")
    expected = {name} | ({"migrate"} if name in MIGRATE else set())
    containers = spec["containers"] + spec.get("initContainers", [])
    states = status["containerStatuses"] + status.get("initContainerStatuses", [])
    require(len(containers) == len(states) == len(expected) and
            {c["name"] for c in containers} == {c["name"] for c in states} == expected, "Container mismatch")
    for c in containers:
        require(c["image"] == entry["imageRef"] and c["imagePullPolicy"] == "IfNotPresent", "Spec mismatch")
    for item in states:
        identity = item["imageID"].removeprefix("docker-pullable://")
        require(identity in (entry["imageRef"], entry["manifestDigest"]), "Runtime manifest mismatch")
        if item["name"] == "migrate":
            require(item["state"]["terminated"]["exitCode"] == 0, "Failed migration")
        else:
            require(item["ready"] and "running" in item["state"], "Unavailable container")
    return dict(image=entry["imageRef"], ready=True, migrationExit=0 if name in MIGRATE else None)


def rollouts(candidate, rendered):
    for name in sorted(dev.APPS):
        kubectl("rollout", "status", "deployment/libraflow-" + name, "--timeout=120s", timeout=135)
    result = {}
    for pod in pods():
        name = pod["metadata"]["labels"]["app.kubernetes.io/component"]
        if name in dev.APPS:
            result.setdefault(name, []).append(runtime(pod, candidate["components"][name]))
    for name in dev.APPS:
        deploy = get("deployment", "libraflow-" + name)
        template = rendered["Deployment", "libraflow-" + name]
        require(verify_subset(pod_spec(template), pod_spec(deploy)) and
                len(result[name]) == deploy["status"]["availableReplicas"] == deploy["spec"]["replicas"] > 0,
                "Deployment reference or readiness mismatch")
    return result


def health():
    results = {}
    for name in ("frontend", *PORTS):
        for attempt in range(6):
            try:
                if name == "frontend":
                    conn = http.client.HTTPConnection("192.168.56.57", 80, timeout=5)
                    try:
                        conn.request("GET", "/")
                        response = conn.getresponse()
                        ok = response.status == 200 and b"<html" in response.read(65536).lower()
                    finally:
                        conn.close()
                else:
                    path = f"/api/v1/namespaces/{NS}/services/http:libraflow-{name}:http/proxy/health/ready"
                    ok = bool(kubectl("get", "--raw", path, timeout=12).strip())
                if ok:
                    break
            except (OSError, http.client.HTTPException, subprocess.SubprocessError):
                pass
            time.sleep(3)
        else:
            raise RuntimeError("Health probe failed for " + name)
        results[name] = "HTTP 200" if name == "frontend" else "HTTP 2xx"
    return results


def live_objects(old):
    # Compare live data and declared pod fields, ignoring server-assigned defaults and status.
    kinds = "deployments,statefulsets,services,configmaps,persistentvolumeclaims,ingresses"
    items = get(kinds, "-l", "app.kubernetes.io/instance=libraflow")["items"]
    live = {(item["kind"], item["metadata"]["name"]): item for item in items}
    require(live.keys() == old.keys(), "Unexpected live inventory")
    for key, declared in old.items():
        actual = live[key]
        require(verify_subset(declared, actual), "Live Helm object drift: " + key[0] + "/" + key[1])
        if key[0] in ("Deployment", "StatefulSet"):
            for field in ("containers", "initContainers"):
                expected = pod_spec(declared).get(field, [])
                observed = pod_spec(actual).get(field, [])
                require(len(expected) == len(observed), "Container drift")
                for a, b in zip(expected, observed):
                    for name in ("env", "envFrom", "command", "args", "volumeMounts"):
                        require(verify_subset(a.get(name, []), b.get(name, [])), "Pod configuration drift")


def diagnostics():
    rows = []
    for pod in pods():
        status = pod["status"]
        for c in status.get("initContainerStatuses", []) + status.get("containerStatuses", []):
            state = c["state"]
            reason = state.get("waiting", {}).get("reason") or state.get("terminated", {}).get("reason")
            if reason:
                rows.append(dict(container=c["name"], reason=reason, restarts=c["restartCount"]))
    return rows


def save(folder, result):
    atomic(folder / "deployment.json", rm.canonical(result))
    atomic(REPORT / "deployment.json", rm.canonical(result))


def admit(candidate, args):
    images = dev.targets(candidate)
    if args.seed or args.retry:
        dev.ready(images, allow_failed=bool(args.retry))
    else:
        proof = rs.read(Path("reports/dev-access.json"))
        require(proof["build"] == candidate["jenkins"]["build"] and
                proof["revision"] == candidate["candidateRevision"] and
                proof["manifest"] == rm.checksum(candidate) and
                0 <= time.time() - proof["verified"] < 300, "Stale or failed access check")
        dev.kubernetes()


def upgrade(args, expected):
    response = rm.parse(helm("upgrade", RELEASE, str(CHART), "--reset-values", *args, "--wait",
                             "--timeout", "10m", "--history-max", "20", "--output", "json", timeout=660))
    require(response["version"] == expected and response["info"]["status"] == "deployed"
            and response["namespace"] == NS and response["name"] == RELEASE, "Unexpected Helm result")
    return dict(status="deployed", revision=expected)


def execute(args, folder, result):
    result["step"] = "release"
    candidate = seed(args.seed) if args.seed else current(args.retry)
    result.update(manifest=rm.checksum(candidate), build=candidate["jenkins"]["build"],
                  revision=candidate["candidateRevision"], chart=candidate["chart"]["gitTree"])
    if args.seed:
        require(not (STATE / "releases").exists() and (STATE / "true").read_text().strip() == rm.SEED,
                "Seed is restricted to the original baseline")
    result["step"] = "access"
    admit(candidate, args)
    result["step"] = "render"
    old = revision(allow_failed=bool(args.retry))
    if args.seed:
        require(old == dict(revision=1, status="deployed"), "Unexpected initial release")
    result["before"] = old
    override = folder / "values.json"
    deterministic = rm.canonical(values(candidate))
    atomic(override, deterministic)
    atomic(REPORT / "values.json", deterministic)
    flags, previous, rendered, changes = render(candidate, override)
    result["changes"] = changes
    result["objects"] = len(rendered)
    result["renderSha256"] = rm.checksum([rendered[k] for k in sorted(rendered)])
    result["step"] = "live-inventory"
    live_objects(previous)
    before = snapshot()
    result["beforeWorkloads"] = before
    result["beforeContainers"] = diagnostics()
    result["step"] = "schema"
    backup = db.client()
    result["beforeSchema"] = db.schemas(backup)
    save(folder, result)
    print("Reviewed", result["objects"], "objects. Image changes", json.dumps(changes, sort_keys=True), flush=True)
    if args.review:
        result.update(status="reviewed", step="review")
        return
    result["step"] = "backup"
    result["backup"] = db.recovery(backup, folder / "recovery")
    save(folder, result)
    print("Verified six private recovery files and empty queues", flush=True)
    result["step"] = "drift-check"
    require(revision(bool(args.retry)) == old and snapshot() == before and
            tree_id(CHART).hex() == candidate["chart"]["gitTree"] and override.read_bytes() == deterministic,
            "State changed during backup")
    live_objects(previous)
    require(db.schemas(backup) == result["beforeSchema"], "Schema changed during backup")
    if not args.seed:
        require(current(args.retry) == candidate, "Published release changed")
        from dev_rollback import prepare
        result["rollback"] = prepare(result)
        require(revision(bool(args.retry)) == old, "Helm changed during recovery preflight")
    if changes or old["status"] == "failed":
        result["step"] = "upgrade"
        result["upgradeRequested"] = True
        save(folder, result)
        result["helm"] = upgrade(flags, old["revision"] + 1)
    else:
        result["helm"] = old
    result["step"] = "rollouts"
    require(revision() == result["helm"] and objects(helm("get", "manifest", RELEASE)) == rendered,
            "Applied release differs")
    result["runtime"] = rollouts(candidate, rendered)
    result["step"] = "storage"
    after = snapshot()
    result["afterWorkloads"] = after
    persistence(before, after, changes)
    result["afterSchema"] = db.schemas(backup)
    require(result["afterSchema"] == result["beforeSchema"], "Unexpected migration changes")
    result["step"] = "health"
    result["health"] = health()
    result["afterContainers"] = diagnostics()
    require(not any(c["reason"] in BAD for c in result["afterContainers"]), "Failed active containers")
    result.update(status="success", step="complete")


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--seed", type=Path, help="Pinned Build 12 evidence for initial revision 1 only")
    modes.add_argument("--retry", help="Exact current accepted SHA-256 after delivery failure")
    parser.add_argument("--review", action="store_true")
    args = parser.parse_args()
    require(socket.gethostname() == NS and os.geteuid() != 0 and Path.home() == Path(dev.ENV["HOME"])
            and os.environ.get("KUBECONFIG") == str(dev.KUBE)
            and os.environ.get("HELM_DRIVER", "secret") == "secret"
            and b"192.168.56.57/" in dev.run(["/usr/sbin/ip", "-4", "-o", "addr"]), "Unexpected DEV host")
    os.umask(0o077)
    os.environ.clear()
    os.environ.update(ENV_COPY)
    ancestors(DELIVERY, os.geteuid())
    mkdir(DELIVERY)
    inspect_path(DELIVERY, directory=True, private=True)
    fd = os.open(DELIVERY, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        attempt = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:12]
        folder = DELIVERY / attempt
        folder.mkdir(mode=0o700)
        result = dict(attempt=attempt, namespace=NS, release=RELEASE, status="blocked", step="start")
        print("DEV attempt", attempt, flush=True)
        try:
            execute(args, folder, result)
        except Exception as exc:
            result["error"] = type(exc).__name__
            if isinstance(exc, subprocess.CalledProcessError):
                result["exit"] = exc.returncode
            if result["step"] not in ("release", "access"):
                try:
                    result["diagnostics"] = diagnostics()
                    result["observedHelm"] = revision(True)
                except Exception:
                    result["diagnosticsIncomplete"] = True
            raise
        finally:
            save(folder, result)
            print("DEV result", result["status"], result["step"], flush=True)
    finally:
        os.close(fd)


if __name__ == "__main__":
    ENV_COPY = {**dev.ENV, **{k: os.environ[k] for k in ("JOB_NAME", "BUILD_NUMBER", "REVISION", "PUBLISH",
                                                        "REGISTRY") if k in os.environ}}
    try:
        main()
    except Exception as error:
        import traceback
        print("Delivery stopped", type(error).__name__,
              [(f.name, f.lineno) for f in traceback.extract_tb(error.__traceback__)][-5:], file=sys.stderr)
        sys.exit(1)
