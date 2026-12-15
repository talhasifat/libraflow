"""Fail closed on unproven recovery targets. Never advance publication or pass a failed delivery."""
import os
from pathlib import Path
import re
import socket
import sys

import dev_deploy as dd
import dev_smoke as smoke
import release_manifest as rm
from publish import require
from release_files import atomic, inspect_path, locked

REPORT = Path("reports/dev-rollback.json")
INITIAL_GOOD = "993976720b52ca784e82a402fc41967719acb40ffa4682c3c68c5ed354f8c7fb"


def private(path):
    inspect_path(path, private=True)
    return dd.rs.read(path)


def attempt(name):
    require(re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{12}", name), "Invalid delivery attempt")
    folder = dd.DELIVERY / name
    inspect_path(folder, directory=True, private=True)
    return folder


def manifest(revision):
    return dd.objects(dd.helm("get", "manifest", dd.RELEASE, "--revision", str(revision)))


def rendered_hash(objects):
    return rm.checksum([objects[k] for k in sorted(objects)])


def target(seed=None):
    proof = private(dd.DELIVERY / "known-good.json")
    number = proof["helm"]["revision"]
    require(type(number) is int and number >= 2 and proof["helm"]["status"] == "deployed"
            and re.fullmatch("[0-9a-f]{32}", proof["run"]), "Unsafe rollback revision")
    folder = attempt(proof["attempt"])
    receipt = private(folder / "deployment.json")
    require(proof == private(folder / ("smoke-" + proof["run"] + ".json"))
            and proof["receipt"] == rm.checksum(receipt)
            and all(proof[k] == receipt[k] for k in ("namespace", "release", "helm", "manifest", "revision",
                                                     "build", "attempt", "renderSha256", "step", "status"))
            and proof["namespace"] == dd.NS and proof["release"] == dd.RELEASE
            and proof["status"] == "success" and proof["step"] == "complete"
            and proof["checks"] == smoke.CHECKS, "Unverified rollback evidence")
    if seed is not None:
        require(rm.checksum(proof) == INITIAL_GOOD and rm.checksum(seed) == dd.rs.ANCHOR, "Wrong drill seed")
        known = seed
    else:
        with locked(dd.STATE, readonly=True):
            store = dd.rs.Store(dd.STATE)
            store.check()  # Validates the full accepted chain and rejects orphan history.
            known = dd.rs.read(store.history(proof["manifest"]) / "release-manifest.json")
        dd.db.migration_sources(known)
    require(rm.checksum(known) == proof["manifest"] and known["candidateRevision"] == proof["revision"]
            and known["jenkins"]["build"] == proof["build"] and receipt["chart"] == known["chart"]["gitTree"]
            and proof["digests"] == {n: v["manifest"] for n, v in dd.dev.targets(known).items()},
            "Known-good release mismatch")
    objects = manifest(number)
    require(rendered_hash(objects) == proof["renderSha256"] and not dd.reviewed(objects, objects, known),
            "Historical Helm contents changed")
    return proof, receipt, known, objects


def secret_versions():
    # Kubernetes assigns a new resourceVersion on changes. Never write Secret data to reports.
    items = dd.get("secrets", "--field-selector=type=Opaque")["items"]
    versions = {s["metadata"]["name"]: [s["metadata"]["uid"], s["metadata"]["resourceVersion"]] for s in items}
    expected = {"libraflow-" + n + "-secret" for n in (*dd.STORES, *dd.PORTS)} | {"libraflow-jwt-public"}
    require(expected <= versions.keys(), "Missing application Secret")
    return {name: versions[name] for name in sorted(expected)}


def prepare(record, seed=None):
    proof, receipt, _, _ = target(seed)
    require(proof["helm"]["revision"] <= record["before"]["revision"]
            and receipt["afterSchema"] == record["beforeSchema"]
            and receipt["afterWorkloads"]["claims"] == record["beforeWorkloads"]["claims"],
            "Incompatible migration or persistent volumes")
    return dict(proof=rm.checksum(proof), secrets=secret_versions())


def backups(record):
    folder = attempt(record["attempt"]) / "recovery"
    inspect_path(folder, directory=True, private=True)
    files = private(folder / "checksums.json")
    require(files == record["backup"]["files"] and len(files) == 6, "Missing recovery set")
    client = dd.db.client()
    for name, entry in files.items():
        require(re.fullmatch(r"[\w.-]+", name) and name not in (".", ".."), "Unsafe recovery path")
        inspect_path(folder / name, private=True)
        require(client.digest(folder / name) == entry, "Recovery integrity failure")
    return client


def guard(record, candidate, seed, report):
    proof, receipt, known, desired = target(seed)
    number = proof["helm"]["revision"]
    current = dd.revision(True)
    require(number <= record["before"]["revision"] and current["revision"] == record["before"]["revision"] + 1
            and rm.checksum(proof) == record["rollback"]["proof"]
            and rm.checksum(candidate) == record["manifest"], "Stale delivery or rollback target")
    applied = manifest(current["revision"])
    require(rendered_hash(applied) == record["renderSha256"], "Unrecognized failed revision")
    changes = dd.reviewed(desired, applied, candidate)
    client = backups(record)
    schema = dd.db.schemas(client)
    require(schema == record["beforeSchema"] == receipt["afterSchema"], "Migration not rollback-compatible")
    before = dd.snapshot()
    require(before["claims"] == record["beforeWorkloads"]["claims"] == receipt["afterWorkloads"]["claims"]
            and before["stores"] == record["beforeWorkloads"]["stores"]
            and secret_versions() == record["rollback"]["secrets"], "Storage or Secret drift")
    require(dd.revision(True) == current, "Concurrent Helm update")
    report.update(target=number, failedHelm=current, manifest=proof["manifest"], digests=proof["digests"],
                  targetReceipt=rm.checksum(proof), schema=schema, backupFilesVerified=6)
    return desired, known, changes, client


def recover(record, candidate, report, seed=None):
    report["step"] = "guard"
    desired, known, changes, client = guard(record, candidate, seed, report)
    report["step"] = "rollback"
    dd.helm("rollback", dd.RELEASE, str(report["target"]), "--no-hooks", "--wait",
            "--history-max", "20", "--timeout", "10m", timeout=660)
    report["step"] = "rollouts"
    restored = dd.revision()
    require(restored["revision"] == report["failedHelm"]["revision"] + 1
            and manifest(restored["revision"]) == desired, "Unexpected restored revision")
    report["recoveredHelm"] = restored
    report["runtime"] = dd.rollouts(known, desired)
    after = dd.snapshot()
    dd.persistence(record["beforeWorkloads"], after, changes)
    report["workloads"] = after
    live = dict(helm=restored, renderSha256=rendered_hash(desired), runtime=report["runtime"], afterWorkloads=after)
    report["step"] = "health"
    report["beforeHealth"] = smoke.verify(known, live)
    report["step"] = "business"
    smoke.run_workflow(live, report)
    require(report["checks"] == smoke.CHECKS, "Incomplete recovery smoke")
    report["step"] = "final"
    report["afterHealth"] = smoke.verify(known, live)
    require(dd.db.schemas(client) == report["schema"] and secret_versions() == record["rollback"]["secrets"]
            and dd.revision() == restored, "Recovered state changed")
    report.update(status="recovered", step="complete", secretsUnchanged=True, persistenceVerified=True)


def handle(record, candidate, report, seed=None):
    report.update(delivery="failed", promotionAllowed=False, status="blocked", attempt=record["attempt"],
                  candidate=record["manifest"], failedStep=record["step"])
    if not record.get("upgradeRequested") or dd.revision(True) == record["before"]:
        report.update(status="no-upgrade", step="no Helm revision to reverse")
        return
    recover(record, candidate, report, seed)


def access():
    require(os.geteuid() != 0 and Path.home() == Path(dd.dev.ENV["HOME"]) and socket.gethostname() == dd.NS
            and os.environ.get("KUBECONFIG") == str(dd.dev.KUBE)
            and b"192.168.56.57/" in dd.dev.run(["/usr/sbin/ip", "-4", "-o", "addr"]), "Wrong DEV host")
    dd.dev.kubernetes(allow_failed=True)
    inspect_path(dd.DELIVERY, directory=True, private=True)


def main():
    os.umask(0o077)
    report = dict(delivery="failed", promotionAllowed=False, status="blocked", step="access")
    try:
        access()
        with locked(dd.DELIVERY):
            report["step"] = "failed-attempt"
            record = dd.rs.read(dd.REPORT / "deployment.json")
            folder = attempt(record["attempt"])
            require(record == private(folder / "deployment.json") and record["release"] == dd.RELEASE
                    and record["namespace"] == dd.NS, "Untrusted failure receipt")
            candidate = dd.current()
            require(rm.checksum(candidate) == record["manifest"], "Wrong failed release")
            if record["status"] == "success":
                report["failure"] = "business-smoke"
            else:
                report["failure"] = "deployment"
            handle(record, candidate, report)
            atomic(folder / "rollback.json", rm.canonical(report))
    except Exception as error:
        report.update(status="blocked", error=type(error).__name__)
    atomic(REPORT, rm.canonical(report))
    print("DEV recovery", report["status"], report["step"], "delivery failed")
    return 1 if report["status"] == "blocked" else 0


if __name__ == "__main__":
    sys.exit(main())
