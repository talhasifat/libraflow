"""One-time operator-only CD-06 test against the original revision 2. Never invoked by the job."""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import http.client
import os
from pathlib import Path
import sys
import threading
import time
import uuid

import dev_deploy as dd
import dev_rollback as rb
import dev_smoke as smoke
import release_manifest as rm
from publish import require
from release_files import atomic, locked


def probe(endpoint):
    host, port, path = endpoint
    conn = http.client.HTTPConnection(host, port, timeout=2)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        response.read(65536)
        return response.status
    except (OSError, http.client.HTTPException):
        return 0
    finally:
        conn.close()


def sample(endpoints, samples, stop):
    with ThreadPoolExecutor(max_workers=5) as pool:
        while not stop.is_set():
            start = time.monotonic()
            at = dt.datetime.now(dt.timezone.utc).isoformat()
            codes = dict(zip(endpoints, pool.map(probe, endpoints.values())))
            samples.append(dict(at=at, codes=codes))
            stop.wait(max(0, 2 - (time.monotonic() - start)))


def drill(folder, report):
    seed, prior = smoke.deployment(True)
    rb.backups(prior)
    report["initialHealth"] = smoke.verify(seed, prior)
    report["step"] = "prepare"
    override = folder / "values.json"
    atomic(override, rm.canonical(dd.values(seed)))
    flags, old, rendered, changes = dd.render(seed, override)
    require(not changes and old == rendered and rb.rendered_hash(rendered) == prior["renderSha256"],
            "Drill must not change any rendered object")
    client = dd.db.client()
    record = dict(attempt=folder.name, before=dd.revision(), beforeWorkloads=dd.snapshot(),
                  beforeSchema=dd.db.schemas(client), manifest=rm.checksum(seed), renderSha256=prior["renderSha256"])
    require(record["before"] == prior["helm"] and record["beforeWorkloads"] == prior["afterWorkloads"],
            "Initial deployment changed")
    record["rollback"] = rb.prepare(record, seed)
    report["step"] = "fresh-backup"
    record["backup"] = dd.db.recovery(client, folder / "recovery")
    rb.backups(record)
    report["backup"] = record["backup"]
    report["step"] = "final-preflight"
    require(dd.db.schemas(client) == record["beforeSchema"] and dd.snapshot() == record["beforeWorkloads"]
            and rb.prepare(record, seed) == record["rollback"]
            and dd.tree_id(dd.CHART).hex() == seed["chart"]["gitTree"]
            and override.read_bytes() == rm.canonical(dd.values(seed)), "Drift during drill")
    dd.live_objects(old)
    endpoints = {"frontend": ("192.168.56.57", 80, "/")}
    for name, port in dd.PORTS.items():
        service = dd.get("service", "libraflow-" + name)["spec"]
        endpoints[name] = (service["clusterIP"], port, "/health/ready")
    samples = []
    stop = threading.Event()
    monitor = threading.Thread(target=sample, args=(endpoints, samples, stop))
    monitor.start()
    try:
        require(dd.revision() == prior["helm"], "Not at revision 2")
        record.update(step="upgrade", upgradeRequested=True)
        atomic(folder / "drill.json", rm.canonical(record))
        print("Revision 2 verified, backups rehashed, rendered change set empty. Starting Helm drill.", flush=True)
        try:
            record["helm"] = dd.upgrade([*flags, "--description", "CD06 verification-only DEV drill"], 3)
            record["step"] = "candidate-verification"
            require(rb.manifest(3) == old, "Drill changed application resources")
            # A single extra negative GET. Never alter production readiness or the immutable evidence.
            host, port, _ = endpoints["user-service"]
            report["negativeProbe"] = probe((host, port, "/health/ready/cd06-intentional-miss"))
            require(report["negativeProbe"] == 200, "Intentional candidate verification failure")
            raise RuntimeError("Negative control unexpectedly returned success")
        except Exception as error:
            report["candidateError"] = type(error).__name__
            atomic(folder / "drill.json", rm.canonical(record))
            print("Candidate rejected at", record["step"], "negative HTTP", report.get("negativeProbe"), flush=True)
            rb.handle(record, seed, report, seed)
    finally:
        stop.set()
        monitor.join()
        atomic(folder / "availability.json", rm.canonical(samples))
        atomic(Path("reports/availability.json"), rm.canonical(samples))
        report["samples"] = len(samples)
    require(report["status"] == "recovered" and report.get("negativeProbe") == 404 and samples
            and report["failedStep"] == "candidate-verification", "Unexpected drill outcome")
    require(rb.private(dd.DELIVERY / "known-good.json")["helm"] == prior["helm"]
            and rm.checksum(rb.private(dd.DELIVERY / "known-good.json")) == rb.INITIAL_GOOD,
            "Original known-good record changed")
    report["drillPassed"] = True


def main():
    os.umask(0o077)
    report = dict(delivery="failed", promotionAllowed=False, status="blocked", step="access")
    try:
        require(sys.argv[1:] == ["--dev-revision-2"] and "BUILD_NUMBER" not in os.environ, "Operator drill only")
        rb.access()
        with locked(dd.DELIVERY):
            name = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:12]
            folder = dd.DELIVERY / name
            folder.mkdir(mode=0o700)
            report.update(attempt=name, step="seed")
            print("Protected DEV drill", name, flush=True)
            try:
                drill(folder, report)
            finally:
                atomic(folder / "rollback.json", rm.canonical(report))
    except Exception as error:
        import traceback
        report.update(error=type(error).__name__, drillPassed=False)
        print("Drill stopped", report["step"], report["error"],
              [(f.name, f.lineno) for f in traceback.extract_tb(error.__traceback__)][-5:], file=sys.stderr)
    atomic(rb.REPORT, rm.canonical(report))
    print("Recovery", report["status"], "candidate delivery failed", flush=True)
    # Recovery never changes the delivery exit code into a success.
    return 1 if report.get("drillPassed") else 2


if __name__ == "__main__":
    sys.exit(main())
