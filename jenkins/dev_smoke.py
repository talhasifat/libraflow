"""Run the existing business workflow only against an attested DEV deployment."""
import argparse
import datetime as dt
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import uuid

import dev_deploy as dd
import release_manifest as rm
from publish import require
from release_files import atomic, inspect_path, locked

INITIAL = "20261215T100910Z-0c1b10929a01"
INITIAL_RECEIPT = "54a0d62a6c4c4866fc16e6f3916b52a0c2e98c5abbac2e986d51aa759dc6226f"
REPORT = Path("reports/dev-smoke.json")
SCRIPT = Path("scripts/check-workflow.mjs")
CHECKS = """librarian-login member-registration member-login catalog-create catalog-search
borrow active-loan borrow-idempotency inventory-decrement single-active-loan borrow-notification
return inventory-restored return-notification returned-loan-history""".split()
EMAIL = "lf-dev-smoke-660739@example.test"


def deployment(initial):
    if initial:
        candidate = dd.seed(Path("seed"))
        attempt = INITIAL
    else:
        candidate = dd.current()
        workspace = dd.rs.read(dd.REPORT / "deployment.json")
        attempt = workspace["attempt"]
    require(re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{12}", attempt), "Invalid attempt")
    folder = dd.DELIVERY / attempt
    inspect_path(folder, directory=True, private=True)
    inspect_path(folder / "deployment.json", private=True)
    record = dd.rs.read(folder / "deployment.json")
    if initial:
        require(rm.checksum(record) == INITIAL_RECEIPT and record["helm"]["revision"] == 2
                and not (dd.STATE / "releases").exists()
                and (dd.STATE / "true").read_text().strip() == rm.SEED, "Unexpected initial deployment")
    else:
        require(record == workspace, "Deployment receipt mismatch")
    require(record["attempt"] == attempt and record["status"] == "success" and record["step"] == "complete"
            and record["namespace"] == dd.NS and record["release"] == dd.RELEASE
            and record["manifest"] == rm.checksum(candidate) and record["build"] == candidate["jenkins"]["build"]
            and record["revision"] == candidate["candidateRevision"]
            and record["chart"] == candidate["chart"]["gitTree"], "Unverified deployment")
    return candidate, record


def verify(candidate, record):
    require(dd.revision() == record["helm"], "Helm revision changed")
    rendered = dd.objects(dd.helm("get", "manifest", dd.RELEASE))
    require(rm.checksum([rendered[k] for k in sorted(rendered)]) == record["renderSha256"]
            and not dd.reviewed(rendered, rendered, candidate), "Unexpected deployed chart")
    dd.live_objects(rendered)
    observed = dd.rollouts(candidate, rendered)
    require(observed == record["runtime"] and dd.snapshot() == record["afterWorkloads"],
            "Deployment changed since rollout")
    return dd.health()


def password(path):
    # Caller holds the delivery lock. Persist before create-only bootstrap so an interruption is safe.
    if not os.path.lexists(path):
        atomic(path, secrets.token_hex(32).encode())
    inspect_path(path, private=True)
    value = path.read_bytes()
    require(re.fullmatch(b"[0-9a-f]{64}", value), "Invalid smoke credential")
    return value + b"\n"


def run_workflow(record, report):
    pod, = [p for p in dd.pods() if p["metadata"]["uid"] in record["afterWorkloads"]["pods"]["user-service"]]
    command = ["/usr/local/bin/kubectl", "--context", dd.NS, "--namespace", dd.NS,
               "exec", "-i", pod["metadata"]["name"], "-c", "user-service", "--"]
    secret = password(dd.DELIVERY / "smoke-librarian")
    read = 'IFS= read -r LIBRARIAN_PASSWORD && export LIBRARIAN_PASSWORD LIBRARIAN_EMAIL="$1" && '
    dd.dev.run(command + ["sh", "-ec", read + 'export LIBRARIAN_NAME="DEV Smoke Librarian" && '
                          'exec node src/bootstrap.js', "bootstrap", EMAIL], secret, timeout=45)
    # Credentials and module source travel over stdin. Exclude the service's own secrets from Node.
    env = ["env", "-i", "PATH=/usr/local/bin:/usr/bin:/bin", "LIBRAFLOW_DEV_SMOKE=1"]
    for name, port in dd.PORTS.items():
        env.append(f"{name.upper().replace('-', '_')}_URL=http://libraflow-{name}:{port}")
    report["step"] = "workflow"
    try:
        output = dd.dev.run(command + env + ["sh", "-ec", read + "exec node --input-type=module -",
                                             "workflow", EMAIL], secret + SCRIPT.read_bytes(), timeout=240)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        # Only fixed checkpoint names may enter evidence, even on timeout.
        report["checks"] = [s for s in (error.stdout or b"").decode(errors="replace").splitlines() if s in CHECKS]
        raise
    require(output.decode().splitlines() == CHECKS, "Missing or unexpected workflow evidence")
    report["checks"] = CHECKS


def execute(initial, report):
    candidate, record = deployment(initial)
    report.update(attempt=record["attempt"], manifest=record["manifest"], revision=record["revision"],
                  build=record["build"], helm=record["helm"], receipt=rm.checksum(record),
                  renderSha256=record["renderSha256"], workflowSha256=rm.sha(SCRIPT.read_bytes()),
                  digests={n: v["manifest"] for n, v in dd.dev.targets(candidate).items()})
    report["step"] = "before"
    report["beforeHealth"] = verify(candidate, record)
    report["step"] = "bootstrap"
    run_workflow(record, report)
    require(report["checks"] == CHECKS, "Incomplete workflow")
    report["step"] = "after"
    report["afterHealth"] = verify(candidate, record)
    require(deployment(initial) == (candidate, record) and dd.revision() == record["helm"], "Release changed")
    report.update(status="success", step="complete", verifiedAt=dt.datetime.now(dt.timezone.utc).isoformat())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--initial", action="store_true", help="Only the pinned CD-04 revision 2 receipt")
    args = parser.parse_args()
    os.umask(0o077)
    report = dict(run=uuid.uuid4().hex, namespace=dd.NS, release=dd.RELEASE, status="blocked", step="access")
    try:
        require(os.geteuid() != 0 and Path.home() == Path(dd.dev.ENV["HOME"]) and socket.gethostname() == dd.NS
                and os.environ.get("KUBECONFIG") == str(dd.dev.KUBE)
                and b"192.168.56.57/" in dd.dev.run(["/usr/sbin/ip", "-4", "-o", "addr"]), "Wrong DEV host")
        dd.dev.kubernetes()
        inspect_path(dd.DELIVERY, directory=True, private=True)
        with locked(dd.DELIVERY):
            report["step"] = "deployment"
            execute(args.initial, report)
            data = rm.canonical(report)
            atomic(dd.DELIVERY / report["attempt"] / ("smoke-" + report["run"] + ".json"), data)
            atomic(REPORT, data)
            atomic(dd.DELIVERY / "known-good.json", data)
    except Exception as error:
        report.update(status="blocked", error=type(error).__name__)
        atomic(REPORT, rm.canonical(report))
        print("DEV smoke blocked at", report["step"], report["error"], file=sys.stderr)
        return 1
    print("DEV smoke passed", len(CHECKS), "checks for", report["manifest"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
