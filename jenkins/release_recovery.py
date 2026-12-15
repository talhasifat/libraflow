"""Exceptional recovery needs the original Jenkins archive AND a protected operator decision."""
import datetime as dt
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from publish import require
from release_files import ancestors, atomic, inspect_path
from release_manifest import JOB, canonical, checksum, parse, report_names, sha

STAGE = "Generate complete release manifest"
APPROVALS = Path("/etc/libraflow/ci/recovery")
BUILDS = Path("/var/lib/jenkins/jobs") / JOB / "builds"


def file_bytes(path):
    inspect_path(path)
    return path.read_bytes()


def gate_proof(reports, receipt):
    """Record only identities, counts and hashes, never test output or credentials."""
    plan = receipt["selection"]
    require(parse(file_bytes(reports / "selection.json")) == plan, "Selection mismatch")
    for field in ("build", "test"):
        require(file_bytes(reports / (field + ".list")).decode().splitlines() == plan[field],
                "Target list mismatch")
    security = receipt["security"]
    require(parse(file_bytes(reports / "trivy-version.json")) == security["trivy"] and
            security["checks"] == dict.fromkeys(report_names(plan), 0), "Incomplete security evidence")
    for name in report_names(plan):
        require(file_bytes(reports / name) == b"", "Missing or nonempty gate report")
    tests = {}
    for service in plan["test"]:
        if service == "frontend":
            continue  # npm run build is a required shell step, not a JUnit suite.
        raw = file_bytes(reports / (service + ".xml"))
        cases = list(ET.fromstring(raw).iter("testcase"))
        require(cases and all(not any(c.tag in ("error", "failure", "skipped") for c in case)
                              for case in cases), f"Nonpassing mandatory tests: {service}")
        tests[service] = dict(count=len(cases), sha256=sha(raw))
    rows = [parse(line) for line in file_bytes(reports / "release.jsonl").splitlines()]
    require(rows == receipt["rows"] and [r["service"] for r in rows] == plan["build"],
            "Incomplete archived publication")
    for row in rows:
        iid = file_bytes(reports / (row["service"] + ".iid")).decode().strip()
        require(iid in (row["digest"], row["configDigest"]), "Scanned image mismatch")
    return dict(job=JOB, build=receipt["build"], revision=plan["head"], receiptSha256=checksum(receipt),
                tests=tests, securitySha256=checksum(security))


def record_failure(reports, build, revision):
    proof = parse(file_bytes(reports / "publication-proof.json"))
    require((proof["job"], proof["build"], proof["revision"]) == (JOB, build, revision),
            "Failure identity mismatch")
    atomic(reports / "manifest-failure.json", canonical(dict(stage=STAGE, proofSha256=checksum(proof))))


def approval_for(build):
    # The Jenkins account cannot supply a workspace approval or select a different path.
    path = APPROVALS / f"{build}.json"
    ancestors(path, 0)
    inspect_path(path, owner=0)
    return parse(path.read_bytes())


def authorize(candidate, receipt):
    build = receipt["build"]
    directory = BUILDS / str(build)
    reports = directory / "archive/reports"
    ancestors(reports, os.geteuid())
    inspect_path(reports, directory=True)
    run = ET.fromstring(file_bytes(directory / "build.xml"))
    require(run.tag == "flow-build" and run.findtext("result") == "FAILURE", "Expected failed workflow")
    proof = gate_proof(reports, receipt)
    require(file_bytes(reports / "publication-proof.json") == canonical(proof),
            "Original Jenkins proof mismatch")
    failure = dict(stage=STAGE, proofSha256=checksum(proof))
    require(file_bytes(reports / "manifest-failure.json") == canonical(failure),
            "Unverified original failure point")
    decision = approval_for(build)
    expected = dict(job=JOB, build=build, revision=candidate["candidateRevision"], result="FAILURE",
                    failedStage=STAGE, tests="PASSED", strictTrivy="PASSED", publication="VERIFIED",
                    manifestSha256=checksum(candidate), receiptSha256=checksum(receipt),
                    proofSha256=checksum(proof), decision="ACCEPT_MANIFEST_RECOVERY")
    require(set(decision) == expected.keys() | {"approver", "ticket", "approvedAt"} and
            all(decision[k] == v for k, v in expected.items()), "Missing or conflicting authorization")
    for field in ("approver", "ticket"):
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,95}", decision[field]), "Invalid approval identity")
    approved = dt.datetime.fromisoformat(decision["approvedAt"])
    require(approved.tzinfo and approved <= dt.datetime.now(dt.timezone.utc), "Invalid approval time")
    return dict(authorization=decision, evidence=proof, failure=failure)
