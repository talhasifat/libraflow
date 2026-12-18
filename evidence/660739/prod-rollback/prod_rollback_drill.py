"""Operator-only Checkpoint 3 drill. Run once, after explicit live approval."""

from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile
import threading
import time


ROOT = Path("/var/lib/libraflow/deployments")
INSTALLED = Path("/usr/local/lib/libraflow/prod-guard")
GUARD = "342eb5f4c9cf4cba2d30d1c6b290918665b5b91870fb9a681caf4cb093cfdb12"
COLLECTOR = "0857ee91da006aac4222d9cc52d302f7a6c0b059c76afc9556fbf0a9d1952bc9"
TARGET = "51805b896fadef1754fdbdfb0fbade6f756327a18688e90219076cd7be16339c"
MANIFEST = "580e5e3bc908854ede57fd9f6ebf4a73a71df1816147911904d022bf6abd60cd"
CHART = "52b7c71a6b878978743917aca2bc4e13a562337a"
CATALOG = "/books-api/api/v1/books"
ATTEMPT = ROOT / "checkpoint-3-rollback-from-11"
PENDING = ROOT / "pending.json"


def check(ok, message):
    if not ok:
        raise ValueError(message)


class DrillVerificationFailed(ValueError):
    """The dedicated negative probe rejected the same-image candidate."""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def private(path):
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
          and stat.S_IMODE(info.st_mode) == 0o600, "Unsafe protected file")
    return path.read_bytes()


def request(endpoint, read=False):
    address, port, host, path = endpoint
    connection = http.client.HTTPConnection(address, port, timeout=1.8)
    start = time.monotonic()
    try:
        connection.request("GET", path, headers={"Host": host, "Accept": "application/json"})
        response = connection.getresponse()
        body = response.read(65537)
        return response.status, round((time.monotonic() - start) * 1000, 1), body if read else b""
    except (OSError, http.client.HTTPException):
        return 0, round((time.monotonic() - start) * 1000, 1), b""
    finally:
        connection.close()


def sample(g, endpoints, rows, stop, ready):
    with ThreadPoolExecutor(max_workers=len(endpoints)) as pool:
        while not stop.is_set():
            start = time.monotonic()
            at = g["now"]().isoformat()
            round_ = {name: {"status": status, "ms": ms}
                      for name, (status, ms, _) in zip(endpoints, pool.map(request, endpoints.values()))}
            rows.append(dict(at=at, endpoints=round_))
            if len(rows) >= 5:
                ready.set()
            stop.wait(max(0, 2 - (time.monotonic() - start)))


def catalog(endpoint, book_id=None):
    path = CATALOG + ("/" + book_id if book_id else "?limit=1")
    status, _, body = request((*endpoint[:3], path), read=True)
    check(status == 200, "Catalog request failed")
    doc = json.loads(body)
    check(doc.get("success") is True, "Invalid catalog response")
    if book_id is None:
        check(isinstance(doc["data"], list) and len(doc["data"]) == 1, "Catalog has no book to verify")
        book_id = doc["data"][0]["id"]
        check(re.fullmatch(r"[a-f0-9]{24}", book_id), "Unexpected public identifier")
        return book_id
    check(doc["data"]["id"] == book_id, "Catalog item was not restored")
    item = doc["data"]
    check(type(item["available_copies"]) is int and 0 <= item["available_copies"] <= item["total_copies"],
          "Invalid catalog inventory")


def endpoints(g, chart):
    ingress = chart["Ingress", "libraflow-ingress"]
    host = ingress["spec"]["rules"][0].get("host") or "localhost"
    probes = {"ingress": ("127.0.0.1", 80, host, "/"),
              "catalog": ("127.0.0.1", 80, host, CATALOG + "?limit=1")}
    for name in g["APPS"]:
        svc = g["get"]("service", "libraflow-"+name)["spec"]
        port, = [p["port"] for p in svc["ports"] if p["name"] == "http"]
        probes[name] = (svc["clusterIP"], port, "localhost", "/" if name == "frontend" else "/health/ready")
    return probes


def run_drill(g, power, report, samples):
    check(not os.path.lexists(PENDING) and not os.path.lexists(ATTEMPT), "Active or previously attempted drill")
    target_raw = private(ROOT / "known-good.json")
    target = json.loads(target_raw)
    check(sha(target_raw) == TARGET and target["revision"] == 11 and g["revision"]() == 11,
          "Live release differs from Build #16 revision 11")
    chart, values = g["release_objects"](11), g["release_values"](11)
    protected = g["protected"]()
    check(g["record"](11, target["digests"], chart, values, protected) == target, "Target drift")
    check(g["tree"](Path("chart")).hex() == CHART, "Installed chart mismatch")
    g["capacity"]()
    g["verify_live"](11, chart, target["digests"], protected)
    rendered = g["run"]("helm", "-n", g["NS"], "template", "libraflow", "chart", "--is-upgrade", "-f", "-",
                        data=g["canonical"](values))
    check(g["objects"](rendered) == chart, "Candidate changes rendered resources")
    probes = endpoints(g, chart)
    book = catalog(probes["catalog"])
    catalog(probes["catalog"], book)
    ATTEMPT.mkdir(mode=0o700)
    report.update(target=11, manifest=MANIFEST, targetSha256=TARGET, step="backup")
    g["save"](ATTEMPT / "previous.json", dict(target, values=values, protected=protected))
    g["shutdown_budget"](power, g["now"](), minutes=18)
    g["exporter_idle"](900)
    report["backup"] = g["backup"]()
    ready, stop = threading.Event(), threading.Event()
    worker = threading.Thread(target=sample, args=(g, probes, samples, stop, ready))
    worker.start()
    try:
        check(ready.wait(18) and all(p["status"] == 200 for row in samples[:5]
              for p in row["endpoints"].values()), "Availability baseline failed")
        with g["backup_idle"](), tempfile.TemporaryDirectory(dir="/dev/shm", prefix="libraflow-cd10-") as scratch:
            scope = g["ScopedKube"](scratch, "https://127.0.0.1:6443",
                                    "/var/lib/rancher/k3s/server/tls/server-ca.crt", g["issue_token"])
            scope.check_identity()
            g["verify_live"](11, chart, target["digests"], protected)
            g["shutdown_budget"](power, g["now"](), minutes=15)
            g["exporter_idle"](900)
            report.update(step="candidate", startedAt=g["now"]().isoformat())
            g["save"](PENDING, dict(attempt=ATTEMPT.name, target=11, manifest=MANIFEST, step="candidate"))
            try:
                scope.run("helm", "upgrade", "libraflow", str(INSTALLED / "chart"), "--reset-values", "-f", "-",
                          "--description", "CD-10 verification-only rollback drill", "--no-hooks", "--wait",
                          "--timeout", g["HELM_TIMEOUT"], "--history-max", "20", data=g["canonical"](values),
                          timeout=g["CLIENT_TIMEOUT"])
                report.update(step="candidate-verification", candidate=12)
                g["verify_live"](12, chart, target["digests"], protected)
                negative, _, _ = request((*probes["user-service"][:3], "/health/ready/cd10-intentional-miss"))
                report.update(negativeProbe=negative, rejectedAt=g["now"]().isoformat())
                check(negative == 404, "Unexpected negative-probe response")
                raise DrillVerificationFailed("Intentional candidate verification failure")
            except (subprocess.CalledProcessError, ValueError, KeyError) as error:
                report["candidateError"] = type(error).__name__
                candidates = dict.fromkeys((11, 12), target["renderedSha256"])
                g["recover"](target, chart, values, protected, candidates, ATTEMPT, report, power)
            report["recoveredAt"] = g["now"]().isoformat()
            PENDING.unlink()
        catalog(probes["catalog"], book)
        catalog(probes["catalog"])
        report["catalogReadPassed"] = True
        stop.wait(12)
        check(any(row["at"] > report["recoveredAt"] for row in samples), "Missing post-recovery samples")
        check(report.get("candidateError") == "DrillVerificationFailed"
              and report["rollbackApplied"] and report["recoveryRevision"] == 13,
              "Recovery ran but the planned demonstration did not pass")
        report["drillVerified"] = True
    finally:
        stop.set()
        worker.join()
        g["save"](ATTEMPT / "availability.json", samples)


def main():
    os.umask(0o077)
    check(sys.argv[1:] == ["--authorized-checkpoint-3-from-11"] and os.geteuid() == 0,
          "Scoped operator authorization required")
    check(Path("/var/lib/cloud/data/instance-id").read_text().strip() == "i-0f1a37f32f9de0575", "Wrong instance")
    os.chdir(INSTALLED)
    check(sha(private(INSTALLED / "prod_node.py")) == GUARD and sha(private(INSTALLED / "backup")) == COLLECTOR,
          "Installed guard or collector drift")
    g = runpy.run_path("prod_node.py", run_name="cd10_guard")
    power = json.load(sys.stdin)
    g["shutdown_budget"](power, g["now"](), minutes=45, fresh=True)
    report, samples = dict(candidateDelivery="failed", promotionAllowed=False, drillVerified=False), []
    with (ROOT / "deployment.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            run_drill(g, power, report, samples)
        except Exception as error:
            report["error"] = type(error).__name__
        if ATTEMPT.is_dir() and "target" in report:
            g["save"](ATTEMPT / "result.json", report)
        public = {k: v for k, v in report.items() if k != "backup"}
        if "backup" in report:
            public["backupSha256"] = report["backup"]["sha256"]
        print(json.dumps(public), flush=True)
    return 1 if report["drillVerified"] else 2


if __name__ == "__main__":
    sys.exit(main())
