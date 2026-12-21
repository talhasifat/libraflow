"""CD-07. Bind one Jenkins input to the current verified DEV release. No PROD client."""
import datetime as dt
import os
from pathlib import Path
import re
import subprocess
import sys

import dev_deploy as dd
import dev_rollback as rollback
import dev_smoke as smoke
import release_manifest as rm
from prod_node import APPROVER
from publish import require
from release_files import atomic, inspect_path, locked

REPORT = Path("reports/prod-approval.json")
WINDOW = dt.timedelta(minutes=15)
GRACE = dt.timedelta(minutes=5)


def now():
    return dt.datetime.now(dt.timezone.utc)


def check_main(revision):
    # SCM polling may queue a newer main while the single executor waits for input.
    env = dict(dd.dev.ENV, CREDENTIALS_DIRECTORY=os.environ["CREDENTIALS_DIRECTORY"],
               GIT_SSH_COMMAND='ssh -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes '
                               '-i "$CREDENTIALS_DIRECTORY/GITHUB_DEPLOY_KEY"')
    result = subprocess.run(["git", "ls-remote", "--exit-code", "git@github.com:talhasifat/libraflow.git",
                             "refs/heads/main"], env=env, capture_output=True, timeout=25, check=True)
    require(result.stdout.split() == [revision.encode(), b"refs/heads/main"], "Candidate superseded on main")


def verified(live=False):
    # Reuse the complete publication chain, workspace pair and protected deployment checks.
    candidate, receipt = smoke.deployment(False)
    proof = rollback.private(dd.DELIVERY / "known-good.json")
    folder = rollback.attempt(receipt["attempt"])
    require(re.fullmatch("[0-9a-f]{32}", proof["run"]), "Invalid DEV run")
    require(proof == rollback.private(folder / ("smoke-" + proof["run"] + ".json"))
            and smoke.REPORT.read_bytes() == rm.canonical(proof)
            and proof["receipt"] == rm.checksum(receipt)
            and all(proof[k] == receipt[k] for k in ("namespace", "release", "helm", "manifest", "revision",
                                                     "build", "attempt", "renderSha256", "step", "status"))
            and proof["checks"] == smoke.CHECKS and proof["workflowSha256"] == rm.sha(smoke.SCRIPT.read_bytes())
            and proof["digests"] == {n: v["manifest"] for n, v in dd.dev.targets(candidate).items()},
            "Missing or inconsistent DEV business evidence")
    health = {n: "HTTP 200" if n == "frontend" else "HTTP 2xx" for n in proof["digests"]}
    require(proof["beforeHealth"] == proof["afterHealth"] == receipt["health"] == health
            and proof["helm"] == dd.revision() and proof["helm"]["status"] == "deployed"
            and proof["helm"]["revision"] >= 2, "DEV release or health mismatch")
    if live:
        require(smoke.verify(candidate, receipt) == health, "DEV drift during approval")
    check_main(proof["revision"])
    if live:
        require(dd.current() == candidate and dd.revision() == proof["helm"], "Release superseded")
    return candidate, proof


def binding(candidate, proof):
    return dict(job=rm.JOB, build=proof["build"], revision=proof["revision"], manifest=rm.checksum(candidate),
                attempt=proof["attempt"], helm=proof["helm"], smokeSha256=rm.checksum(proof),
                digests=proof["digests"], loanExporterApproved=False)


def message(candidate, proof):
    lines = [f"PROD review for {rm.JOB} #{proof['build']} | Git {proof['revision']}",
             f"Manifest SHA-256 {proof['manifest']}",
             "Changed images: " + (", ".join(candidate["changedComponents"]) or "none (chart only)"),
             "Strict Trivy PASS. 0 HIGH / 0 CRITICAL at image verification. Inherited evidence retained.",
             f"DEV Helm {proof['helm']['revision']} | five digests matched | health passed | "
             f"{len(proof['checks'])}/{len(smoke.CHECKS)} business checks passed.",
             f"Use {APPROVER} to decide on the five DEV-tested images below (15 minutes)."]
    for name, digest in sorted(proof["digests"].items()):
        lines.append(f"{name} {digest}")
    lines.append("EXCLUDED: loan-export " + candidate["components"]["loan-export"]["manifestDigest"]
                 + " requires separate approval.")
    return "\n".join(lines)


def prepare():
    candidate, proof = verified()
    start = now()
    require(dt.timedelta(0) <= start - dt.datetime.fromisoformat(proof["verifiedAt"]) < GRACE,
            "Stale DEV verification")
    request = dict(**binding(candidate, proof), requestedAt=start.isoformat(),
                   expiresAt=(start + WINDOW).isoformat())
    folder = rollback.attempt(proof["attempt"])
    path = folder / "prod-request.json"
    require(not os.path.lexists(path) and not os.path.lexists(folder / "prod-approval.json"),
            "This attempt already has an approval request")
    atomic(path, rm.canonical(request))
    # Jenkins retains this handle across input. Never read the displayed checksum back from the workspace.
    print(proof["attempt"] + "." + rm.checksum(request))
    print(message(candidate, proof))


def decide(handle, decision, actor):
    attempt, digest = handle.split(".", 1)
    folder = rollback.attempt(attempt)
    request = rollback.private(folder / "prod-request.json")
    path = folder / "prod-approval.json"
    require(rm.checksum(request) == digest and request["attempt"] == attempt
            and not os.path.lexists(path), "Invalid or already decided request")
    when = now()
    expires = dt.datetime.fromisoformat(request["expiresAt"])
    result = dict(**request, requestSha256=digest, decidedAt=when.isoformat(), decision="BLOCKED",
                  approver=actor if re.fullmatch(r"[A-Za-z0-9_.@-]{1,96}", actor) else None)
    try:
        if decision == "INTERRUPTED":
            result.update(decision="TIMED_OUT" if when >= expires else "CANCELLED", approver=None)
            return
        # Overall/Administer can submit any Jenkins input, even with submitter set.
        require(actor == APPROVER and decision in ("APPROVE", "REJECT"), "Unauthorized or invalid decision")
        if decision == "REJECT":
            result["decision"] = "REJECTED"
            return
        require(dt.datetime.fromisoformat(request["requestedAt"]) <= when < expires, "Expired approval")
        candidate, proof = verified(live=True)
        require(all(request[k] == v for k, v in binding(candidate, proof).items())
                and when <= now() < when + GRACE, "Approval no longer matches verified release")
        result["decision"] = "APPROVED"
    finally:
        atomic(path, rm.canonical(result))
        atomic(REPORT, rm.canonical(result))
        print("PROD decision", result["decision"], "for", request["manifest"])


def main():
    os.umask(0o077)
    inspect_path(dd.DELIVERY, directory=True, private=True)
    with locked(dd.DELIVERY):
        if sys.argv[1:] == ["prepare"]:
            prepare()
        else:
            require(sys.argv[1:] == ["decide"], "Unexpected approval command")
            decide(os.environ["PROD_REQUEST"], os.environ["PROD_DECISION"], os.environ.get("PROD_ACTOR", ""))


if __name__ == "__main__":
    main()
