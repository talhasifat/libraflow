"""One-shot PROD guard, invoked only by the pinned SSH forced command over SSM."""
from contextlib import contextmanager
import base64
import copy
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import time
import select
import subprocess
import sys
import tempfile

import yaml

INSTANCE = "i-0f1a37f32f9de0575"
DEPLOYER = "jenkins-deployer"
REGISTRY = "072262450408.dkr.ecr.us-east-2.amazonaws.com"
NS = "libraflow-prod"
APPS = ("user-service", "book-service", "loan-service", "notification-service", "frontend")
ROOT = Path("/var/lib/libraflow/deployments")
GUARD_PROTOCOL = 4
APPROVER = "libraflow-ci-admin"
STOP_PREFIX = "trainee-30260-libraflow-schedule-stop-"
BACKUPS = Path("/var/lib/libraflow/backups")
PROVIDER = "93cb405e50ac98fe1bd18757a1900794c14111705bd996f19728791aca9b5590"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return dt.datetime.now(dt.timezone.utc)


def shutdown_budget(power, at, *, minutes, fresh=False):
    require(set(power) == {"observedAt", "stopAt", "schedule"} and
            re.fullmatch(re.escape(STOP_PREFIX) + r"[0-9]{8}", power["schedule"]), "Missing PROD shutdown evidence")
    observed, stop = (dt.datetime.fromisoformat(power[k]) for k in ("observedAt", "stopAt"))
    require(observed.utcoffset() == dt.timedelta(0) and stop.utcoffset() == dt.timedelta(0) and
            observed < stop, "Invalid PROD shutdown evidence")
    if fresh:
        require(-dt.timedelta(seconds=10) <= at-observed <= dt.timedelta(seconds=120), "Stale PROD shutdown evidence")
    require(stop - at > dt.timedelta(minutes=minutes), "Insufficient time before scheduled PROD shutdown")


class ExporterBusy(Exception):
    """An explicit scheduling refusal from the installed backup collector."""


def exporter_idle(seconds):
    try:
        run("/usr/bin/python3", "-IB", "backup", "exporter-idle", str(seconds))
    except subprocess.CalledProcessError as exc:
        # The existing collector also exits 1 for unknown state. Fail closed on
        # anything except its exact, non-sensitive exporter scheduling messages.
        if exc.returncode == 1 and (exc.stderr or b"").strip() in (
            b"Backup failed: The next loan exporter launch is too close for this operation.",
            b"Backup failed: The scheduled loan exporter can still be dispatched.",
            b"Backup failed: The loan exporter has active or unfinished work.",
        ):
            raise ExporterBusy from exc
        raise


@contextmanager
def backup_idle():
    # The standalone database collector uses this same lock. Hold it across all
    # Helm actions and recovery, after the release's own backup has finished.
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    info = BACKUPS.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077,
            "Unsafe PROD backup directory")
    fd = os.open(BACKUPS/".collect.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        info = os.fstat(lock.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and
                info.st_nlink == 1 and stat.S_IMODE(info.st_mode) == 0o600, "Unsafe PROD backup lock")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("A conflicting PROD backup collection is active") from exc
        yield


def validate(payload, at):
    m, a = payload["manifest"], payload["approval"]
    requested, expires, decided, issued = map(dt.datetime.fromisoformat,
        [a["requestedAt"], a["expiresAt"], a["decidedAt"], payload["issuedAt"]])
    require(requested <= decided < expires == requested + dt.timedelta(minutes=15)
            and decided <= issued < decided + dt.timedelta(minutes=5)
            and issued <= at < issued + dt.timedelta(seconds=90), "Stale release")
    require(payload["instance"] == INSTANCE and a["job"] == "libraflow-main-ci" and a["approver"] == APPROVER
            and a["decision"] == "APPROVED" and a["loanExporterApproved"] is False
            and a["manifest"] == sha(canonical(m)) and a["revision"] == m["candidateRevision"]
            and m["jenkins"] == dict(job=a["job"], build=a["build"]) and type(a["build"]) is int
            and a["build"] > 13 and set(a["digests"]) == set(APPS)
            and set(m["components"]) == set(APPS) | {"loan-export"}
            and m["loanExporterPromotion"] == dict(eligibleEnvironments=["PROD"], automaticPromotion=False,
                                                    decision="PENDING_SEPARATE_APPROVAL"), "Invalid release")
    request = {k: v for k, v in a.items() if k not in ("approver", "decision", "decidedAt", "requestSha256")}
    require(sha(canonical(request)) == a["requestSha256"], "Mismatched approval request")
    for name, digest in a["digests"].items():
        entry = m["components"][name]
        require(re.fullmatch("sha256:[a-f0-9]{64}", digest) and entry["manifestDigest"] == digest
                and entry["security"]["gate"] == "PASSED" and entry["eligibleEnvironments"] == ["DEV", "PROD"]
                and entry["imageRef"] == image(name, digest), "Unexpected deployment image")
    return a


def image(name, digest):
    return f"{REGISTRY}/trainee-30260-libraflow-ecr-{name}@{digest}"


def tree(path):
    def oid(kind, data):
        return hashlib.sha1(kind + b" " + str(len(data)).encode() + b"\0" + data).digest()
    entries = []
    for child in path.iterdir():
        name = child.name.encode()
        require(not child.is_symlink(), "Unsafe chart entry")
        if child.is_dir():
            entries.append((name+b"/", b"40000 "+name+b"\0"+tree(child)))
        else:
            entries.append((name, b"100644 "+name+b"\0"+oid(b"blob", child.read_bytes())))
    return oid(b"tree", b"".join(v for _, v in sorted(entries)))


def run(*args, data=None, timeout=45):
    return subprocess.run(args, input=data, timeout=timeout, check=True, capture_output=True,
                          env=dict(PATH="/usr/local/bin:/usr/bin:/bin", HOME="/root", HELM_DRIVER="configmap",
                                   KUBECONFIG="/etc/rancher/k3s/k3s.yaml")).stdout


def signed_input(stream):
    packet = json.loads(stream.readline(24000))
    raw = base64.b64decode(packet["envelope"], validate=True)
    sig = base64.b64decode(packet["signature"], validate=True)
    require(len(raw) <= 12000 and len(sig) == 384, "Invalid signature input")
    with tempfile.NamedTemporaryFile() as signature:
        signature.write(sig)
        signature.flush()
        run("openssl", "dgst", "-sha256", "-verify", "public", "-signature", signature.name, data=raw)
    envelope = json.loads(raw)
    require(raw == canonical(envelope) and set(envelope) == {"protocol", "payload"}
            and envelope["protocol"] == GUARD_PROTOCOL, "Unsupported PROD guard protocol")
    payload = envelope["payload"]
    validate(payload, now())
    shutdown_budget(payload["power"], now(), minutes=45, fresh=True)
    require(tree(Path("chart")).hex() == payload["manifest"]["chart"]["gitTree"], "Wrong installed chart")
    return payload


def helm(*args, timeout=60):
    return run("helm", "-n", NS, *args, timeout=timeout)


def kube(*args):
    return run("kubectl", "-n", NS, *args)


def get(*args):
    return json.loads(kube("get", *args, "-o", "json"))


def revision():
    row, = json.loads(helm("history", "libraflow", "--max", "1", "-o", "json"))
    require(row["status"] == "deployed", "Unresolved Helm release")
    return int(row["revision"])


def objects(raw):
    docs = [o for o in yaml.safe_load_all(raw) if o]
    found = {(o["kind"], o["metadata"]["name"]): o for o in docs}
    require(len(docs) == len(found) and ("CronJob", "libraflow-loan-export") in found, "Invalid chart inventory")
    return found


def expected_change(previous, name, old, new):
    desired = copy.deepcopy(previous)
    pod = desired["Deployment", "libraflow-"+name]["spec"]["template"]["spec"]
    containers = pod["containers"] + pod.get("initContainers", [])
    expected = [name] + (["migrate"] if name in ("user-service", "loan-service") else [])
    require([c["name"] for c in containers] == expected, "Unexpected container inventory")
    for c in containers:
        require(c["image"] == image(name, old) and c["imagePullPolicy"] == "IfNotPresent", "Image drift")
        c["image"] = image(name, new)
    return desired


def migrations():
    for database, query, expected in (
        ("users_db", "SELECT migration_name,checksum,finished_at IS NOT NULL,rolled_back_at IS NULL,"
         "applied_steps_count FROM _prisma_migrations",
         b"20260101000000_initial|18f600b4b1b2c3a421ca88a4159f7c11e161dcc146cbbc2d35116e95d455ecc0|t|t|1"),
        ("loans_db", "SELECT version_num FROM alembic_version", b"20260101_initial")):
        actual = kube("exec", "libraflow-postgres-0", "-c", "postgres", "--", "env",
                      "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=10000",
                      "psql", "-XwAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database, "-c", query)
        require(actual.strip() == expected, "Unreviewed schema version")


def capacity():
    node, = get("nodes")["items"]
    cond = {x["type"]: x["status"] for x in node["status"]["conditions"]}
    require(cond["Ready"] == "True" and all(cond[k] == "False" for k in
            ("MemoryPressure", "DiskPressure", "PIDPressure")) and not node["spec"].get("unschedulable"),
            "Node unavailable")
    available = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1])
    require(available >= 512*1024 and shutil.disk_usage("/").free >= 5*2**30, "Low headroom")
    run("systemctl", "is-active", "--quiet", "libraflow-loan-export-broker.service")
    require(sha(Path("/usr/local/libexec/libraflow/ecr-credential-provider").read_bytes()) == PROVIDER
            and REGISTRY in Path("/etc/rancher/k3s/ecr-credential-provider.yaml").read_text(), "Provider mismatch")


def protected():
    cron = get("cronjob", "libraflow-loan-export")
    require(not cron["spec"]["suspend"] and not cron.get("status", {}).get("active"), "Exporter unavailable or busy")
    pvcs = get("pvc")["items"]
    stores = get("statefulsets")["items"]
    require({x["metadata"]["name"] for x in pvcs} == {"libraflow-"+suffix for suffix in
            ("postgres-data", "mongodb-data", "rabbitmq-data", "loan-export-state")}
            and all(x["status"]["phase"] == "Bound" and
            x["spec"]["storageClassName"] == "libraflow-local-retain" for x in pvcs), "Storage drift")
    require(len(stores) == 3 and all(x["status"].get("readyReplicas") == 1 for x in stores), "Store not ready")
    secrets = get("secrets", "--field-selector=type=Opaque")["items"]
    required = {"libraflow-"+n+"-secret" for n in (*APPS[:-1], "postgres", "mongodb", "rabbitmq")}
    require(required | {"libraflow-jwt-public"} <= {s["metadata"]["name"] for s in secrets}, "Missing Secrets")
    return dict(cron=sha(canonical(cron["spec"])), volumes={x["metadata"]["uid"]: x["spec"]["volumeName"] for x in pvcs},
                secrets={x["metadata"]["uid"]: x["metadata"]["resourceVersion"] for x in secrets},
                stores=sorted(x["metadata"]["uid"] for x in stores))


def runtime(digests):
    pods = get("pods")["items"]
    for name, digest in digests.items():
        dep = get("deployment", "libraflow-"+name)
        status = dep["status"]
        count = 1 if name == "notification-service" else 2
        require(status["observedGeneration"] == dep["metadata"]["generation"] and
                dep["spec"]["replicas"] == status.get("readyReplicas") == status.get("updatedReplicas")
                == status.get("availableReplicas") == count, "Rollout incomplete")
        selected = [p for p in pods if p["metadata"]["labels"].get("app.kubernetes.io/component") == name
                    and "deletionTimestamp" not in p["metadata"] and p["status"]["phase"] not in ("Failed", "Succeeded")]
        require(len(selected) == count, "Unexpected active pods")
        for pod in selected:
            spec, state = pod["spec"], pod["status"]
            items = state["containerStatuses"] + state.get("initContainerStatuses", [])
            containers = spec["containers"] + spec.get("initContainers", [])
            expected = {name, "migrate"} if name in ("user-service", "loan-service") else {name}
            require(len(items) == len(containers) == len(expected) and {c["name"] for c in items} == expected
                    and all(c["image"] == image(name, digest) for c in containers)
                    and all(c["imageID"].split("@")[-1] == digest and
                            (c["state"]["terminated"]["exitCode"] == 0 if c["name"] == "migrate" else c["ready"])
                            for c in items), "Runtime digest or readiness mismatch")
        path = "/" if name == "frontend" else "/health/ready"
        require(kube("get", "--raw", f"/api/v1/namespaces/{NS}/services/http:libraflow-{name}:http/proxy{path}").strip(),
                "Empty health response")


def backup():
    info = json.loads(run("/usr/bin/python3", "-IB", "backup", "collect", timeout=480))
    path = BACKUPS / info["archive"]
    require(path.is_file() and not path.is_symlink() and path.stat().st_uid == 0
            and not path.stat().st_mode & 0o077 and path.stat().st_size == info["bytes"] > 0, "Missing private backup")
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == info["sha256"], "Damaged backup")
    return {k: info[k] for k in ("archive", "sha256", "bytes")}


def save(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(canonical(value))
        f.flush()
        os.fsync(f.fileno())
    os.chmod(f.name, 0o600)
    os.replace(f.name, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def issue_token():
    status = json.loads(kube("create", "token", DEPLOYER, "--duration=10m", "-o", "json"))["status"]
    return dict(token=status["token"], expires=status["expirationTimestamp"])


class ScopedKube:
    """Use client-go tokenFile reloads, with bounded subprocesses and private storage."""

    def __init__(self, scratch, server, ca, acquire):
        self.root = Path(scratch)
        self.acquire = acquire
        self.renew_at = 0
        config = self.root/"kubeconfig"
        config.write_bytes(canonical({"apiVersion": "v1", "kind": "Config",
            "clusters": [{"name": "prod", "cluster": {"server": server, "certificate-authority": str(ca),
                                                       "tls-server-name": "127.0.0.1"}}],
            "users": [{"name": "ci", "user": {"tokenFile": str(self.root/"token")}}],
            "contexts": [{"name": "prod", "context": {"cluster": "prod", "user": "ci", "namespace": NS}}],
            "current-context": "prod"}))
        self.env = dict(PATH="/usr/local/bin:/usr/bin:/bin", HOME=str(self.root),
                        KUBECONFIG=str(config), HELM_DRIVER="configmap")

    def refresh(self):
        packet = self.acquire()
        remaining = (dt.datetime.fromisoformat(packet["expires"]) - now()).total_seconds()
        require(180 < remaining <= 620 and re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", packet["token"]),
                "Invalid token lifetime or format")
        fd = os.open(self.root/"token.next", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as tmp:
            tmp.write(packet["token"].encode())
        os.replace(self.root/"token.next", self.root/"token")
        self.renew_at = time.monotonic() + 120

    def run(self, tool, *args, timeout=40, data=None):
        if time.monotonic() >= self.renew_at:
            self.refresh()
        command = [tool, "-n", NS, *args]
        deadline = time.monotonic() + timeout
        with subprocess.Popen(command, env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as proc:
            try:
                while True:
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise subprocess.TimeoutExpired(command, timeout)
                    try:
                        out, err = proc.communicate(data, timeout=min(left, max(0.1, self.renew_at-time.monotonic())))
                        if proc.returncode:
                            raise subprocess.CalledProcessError(proc.returncode, command, out, err)
                        return out
                    except subprocess.TimeoutExpired:
                        data = None
                        if time.monotonic() >= self.renew_at and time.monotonic() < deadline:
                            self.refresh()
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

    def check_identity(self):
        result = json.loads(self.run("kubectl", "auth", "whoami", "-o", "json"))
        require(result["status"]["userInfo"]["username"] == f"system:serviceaccount:{NS}:{DEPLOYER}",
                "Wrong PROD ServiceAccount")


def receive(stream, timeout, limit=32768):
    require(select.select([stream], [], [], timeout)[0], "Guard channel timed out")
    raw = stream.readline(limit)
    require(raw.endswith(b"\n"), "Guard channel interrupted or invalid")
    return json.loads(raw)


class UpgradeFailed(Exception):
    """Jenkins reported a terminated, failed Helm or rollout command."""


def request_upgrade(name, filename, revision):
    stream = sys.stdin.buffer
    emit(dict(component=name, revision=revision, valuesSha256=sha(Path(filename).read_bytes())))
    until = time.monotonic() + 600
    while True:
        response = receive(stream, max(0, until-time.monotonic()), limit=128)
        if response == {"renew": name}:
            emit(dict(credential=name, **issue_token()))
        elif response == {"completed": name}:
            return
        elif response == {"failed": name}:
            raise UpgradeFailed(name)
        else:
            raise ValueError("Upgrade not acknowledged")


def emit(message):
    print(json.dumps(message, separators=(",", ":")), flush=True)


# Revision 6 was independently verified in the CD-08 checkpoint. Never seed from
# a newer unrecorded revision when protected state is missing.
SEED_REVISION = 6
SEED_RENDER = "92e6ef1faf49f966547b804ece4e4d060dd364f46f3a7af1713d73d44e3aee98"
SEED_VALUES = "a349bf09f8131709bba24ccb3c80ba6402bd5b54c48a0a63992622d829ef3805"
HELM_TIMEOUT = "5m"
CLIENT_TIMEOUT = 390


def release_objects(at=None):
    args = ("--revision", str(at)) if at is not None else ()
    return objects(helm("get", "manifest", "libraflow", *args))


def rendered(state):
    return sha(canonical([state[k] for k in sorted(state)]))


def release_values(at=None):
    args = ("--revision", str(at)) if at is not None else ()
    return json.loads(helm("get", "values", "libraflow", *args, "-o", "json"))


def record(rev, digests, chart, values, protected_state):
    require(type(rev) is int and rev > 0 and set(digests) == set(APPS) and
            all(re.fullmatch(r"sha256:[0-9a-f]{64}", d) for d in digests.values()), "Invalid PROD record")
    return dict(revision=rev, digests=digests.copy(), renderedSha256=rendered(chart),
                valuesSha256=sha(canonical(values)), protectedSha256=sha(canonical(protected_state)))


def known_good(current):
    path = ROOT/"known-good.json"
    if not os.path.lexists(path):
        require(current["revision"] == SEED_REVISION and current["renderedSha256"] == SEED_RENDER and
                current["valuesSha256"] == SEED_VALUES,
                "Missing verified PROD known-good record")
        save(path, current)
    else:
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_nlink == 1, "Unsafe PROD known-good record")
        data = path.read_bytes()
        require(data == canonical(current), "PROD differs from protected known-good record")
    return current


def verify_live(rev, expected, digests, guard):
    require(revision() == rev and release_objects() == expected, "Applied Helm release mismatch")
    runtime(digests)
    migrations()
    require(protected() == guard and revision() == rev, "Final PROD drift")


def recover(target, chart, values, guard, candidates, folder, report, power):
    """Recover only after the caller confirmed Helm stopped or the guard verified the step itself."""
    report.update(status="recovery-blocked", step="rollback-preflight")
    save(folder/"progress.json", report)
    shutdown_budget(power, now(), minutes=8)
    exporter_idle(600)
    migrations()
    require(protected() == guard, "Protected PROD state changed")
    old = target["revision"]
    require(release_objects(old) == chart and release_values(old) == values, "Rollback history changed")
    last, = json.loads(helm("history", "libraflow", "--max", "1", "-o", "json"))
    latest = int(last["revision"])
    require(last["status"] in ("deployed", "failed") and latest in candidates and
            rendered(release_objects(latest)) == candidates[latest], "Ambiguous or foreign Helm write")
    if last["status"] == "deployed" and latest == old:
        # A confirmed failure before Helm changed the release can recover without a write.
        try:
            verify_live(old, chart, target["digests"], guard)
        except (ValueError, KeyError, subprocess.SubprocessError):
            pass
        else:
            report.update(rollbackApplied=False, recoveryRevision=old)
    if "recoveryRevision" not in report:
        report.update(status="rollback-failed", step="helm-rollback")
        save(folder/"progress.json", report)
        with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="libraflow-rollback-") as work:
            session = ScopedKube(work, "https://127.0.0.1:6443",
                                 "/var/lib/rancher/k3s/server/tls/server-ca.crt", issue_token)
            session.check_identity()
            require(protected() == guard and release_objects(old) == chart, "Rollback target changed")
            observed, = json.loads(session.run("helm", "history", "libraflow", "--max", "1", "-o", "json"))
            require(observed == last, "Concurrent Helm operation before recovery")
            shutdown_budget(power, now(), minutes=8)
            exporter_idle(600)
            session.run("helm", "rollback", "libraflow", str(old), "--wait", "--no-hooks",
                        "--timeout", HELM_TIMEOUT, "--history-max", "20", timeout=CLIENT_TIMEOUT)
        report.update(rollbackApplied=True, recoveryRevision=latest+1)

    report.update(status="rollback-failed", step="verify-recovery")
    save(folder/"progress.json", report)
    recovered = report["recoveryRevision"]
    availability = []
    for sample in range(3):
        if sample:
            time.sleep(5)
        verify_live(recovered, chart, target["digests"], guard)
        availability.append(now().isoformat())
    require(release_values() == values, "Recovered Helm values changed")
    state = dict(target, revision=recovered)
    save(ROOT/"known-good.json", state)
    report.update(status="recovered", step="rollback-verified", rollbackTarget=old,
                  recoveredDigests=target["digests"], availabilitySamples=availability,
                  knownGoodSha256=sha(canonical(state)))


def deploy(payload, folder, report):
    approval = validate(payload, now())
    power = payload["power"]
    shutdown_budget(power, now(), minutes=45)
    exporter_idle(600)
    with backup_idle():
        before = revision()
    values = release_values()
    old = {n: values["applications"][n]["image"]["digest"] for n in APPS}
    original = release_objects()
    require(values["environment"] == "prod" and values["loanExport"]["enabled"]
            and not values["loanExport"]["suspend"], "Unexpected PROD configuration")
    capacity()
    guard = protected()
    verify_live(before, original, old, guard)
    target = known_good(record(before, old, original, values, guard))
    report.update(previousRevision=before, previousDigests=old, revision=before, completed=[])
    save(folder/"previous.json", dict(target, values=values, protected=guard))
    steps, planned = [], original
    desired = copy.deepcopy(values)
    for name in APPS:
        digest = approval["digests"][name]
        if old[name] == digest:
            continue
        planned = expected_change(planned, name, old[name], digest)
        desired["applications"][name]["image"]["digest"] = digest
        filename = folder/(name+".json")
        save(filename, desired)
        require(objects(helm("template", "libraflow", "chart", "--is-upgrade", "-f", str(filename))) == planned,
                "Chart changes outside approved images")
        steps.append((name, filename, planned))
    report["step"] = "backup"
    if steps:
        shutdown_budget(power, now(), minutes=18)
        exporter_idle(600)
        report["backup"] = backup()
        migrations()
    with backup_idle():
        current = old.copy()
        candidates = {before: target["renderedSha256"]}
        try:
            for name, filename, expected in steps:
                shutdown_budget(power, now(), minutes=15)
                exporter_idle(900)
                capacity()
                require(revision() == report["revision"] and protected() == guard, "Concurrent PROD change")
                next_rev = report["revision"] + 1
                candidates[next_rev] = rendered(expected)
                report.update(step="upgrade-in-flight", component=name, expectedRevision=next_rev)
                save(folder/"progress.json", report)
                # EOF, lost response or timeout is ambiguous. Leave pending rather than
                # racing a possible Helm writer. Only a confirmed failure allows rollback.
                request_upgrade(name, filename, report["revision"])
                report.update(step="verify", revision=next_rev)
                current[name] = approval["digests"][name]
                verify_live(next_rev, expected, current, guard)
                report["completed"].append(name)
                save(folder/"progress.json", report)
            report["step"] = "final-verification"
            verify_live(report["revision"], planned, approval["digests"], guard)
            require(current == approval["digests"] and release_values() == desired, "Final release differs from DEV")
        except Exception as exc:
            confirmed = isinstance(exc, UpgradeFailed) or report["step"] in ("verify", "final-verification")
            if not steps or not confirmed:
                raise
            report["failureType"] = type(exc).__name__
            recover(target, original, values, guard, candidates, folder, report, power)
            return

        accepted = record(report["revision"], current, planned, desired, guard)
        save(ROOT/"known-good.json", accepted)
        report.update(status="success", step="complete", digests=current, health=list(APPS),
                      knownGoodSha256=sha(canonical(accepted)))


def dispatch(payload):
    a = payload["approval"]
    pending = ROOT/"pending.json"
    report = dict(status="blocked", step="preflight", manifest=a["manifest"], build=a["build"],
                  approvalSha256=sha(canonical(a)), instance=INSTANCE, shutdown=payload["power"])
    if os.path.lexists(pending):
        emit(dict(report, step="previous-deployment-pending"))
        raise ValueError("Unresolved previous deployment. Inspect recovery state.")
    folder = ROOT/a["manifest"]
    folder.mkdir(mode=0o700)
    save(folder/"release.json", payload)
    marker = report.copy()
    save(pending, marker)
    try:
        deploy(payload, folder, report)
    except Exception as exc:
        # The first progress record precedes any Helm request. Never clear a
        # pending rollout after a write, an ambiguous failure or marker drift.
        refused = (isinstance(exc, ExporterBusy) and report["step"] in ("preflight", "backup")
                   and not report.get("completed") and not os.path.lexists(folder/"progress.json"))
        if refused:
            report["step"] = "exporter-busy"
        save(folder/"result.json", report)
        if refused and not pending.is_symlink() and pending.read_bytes() == canonical(marker):
            save(folder/"pending.reconciled.json", marker)
            pending.unlink()
        emit(report)
        raise
    save(folder/"result.json", report)
    require(report["status"] in ("success", "recovered"), "Incomplete delivery")
    pending.unlink()
    emit(report)


def main():
    os.umask(0o077)
    require(os.geteuid() == 0 and Path("/var/lib/cloud/data/instance-id").read_text().strip() == INSTANCE,
            "Unexpected instance")
    os.chdir("/usr/local/lib/libraflow/prod-guard")
    payload = signed_input(sys.stdin.buffer)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not ROOT.is_symlink() and ROOT.stat().st_uid == 0 and not ROOT.stat().st_mode & 0o077, "Unsafe state")
    with (ROOT/"deployment.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        dispatch(payload)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("PROD stopped:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
