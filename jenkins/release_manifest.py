"""Canonical release candidates, derived only from verified publication evidence."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from affected import TARGETS
from publish import identity, require, verify

JOB = "libraflow-main-ci"
REGISTRY = "072262450408.dkr.ecr.us-east-2.amazonaws.com"
SEED = "ed0a18f604acdc901ea805ea15974e81aac0d67d"
CHART = "helm/libraflow"
PROMOTION = dict(eligibleEnvironments=["PROD"], decision="PENDING_SEPARATE_APPROVAL",
                 automaticPromotion=False)
# Original bytes reviewed independently of the candidate and its checksum.
PINS = {
    "jenkins.json": "ca785c453404f7fd71e26f2e8bd85e3a5781958deb0e657d0a58ac823d10bcc1",
    "verified-ecr.json": "cd36eb0bdf07758f86216126bc54ac37516d061b460dd8ad6c8c6afb40f1e33b",
    "selection.json": "e1310708042259392482d88489fa18028f7dbe12fd0289346ea642e00e99a581",
    "release.jsonl": "8e3d1fa3da792a0678d49a437e6cc5c3d7c3006678e9f21777753a36ae0af8c4",
    "trivy-version.json": "57a36b6faf87498f3ca2d7cc0344aad2f46ca8ff4a2fc252a98a4b76beab74b2",
}


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON key")
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique)


def canonical(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checksum(value):
    return sha(canonical(value))


SCHEMA = parse(Path(__file__).with_name("release-manifest.schema.json").read_bytes())


def enforce(value, rule=SCHEMA, path="$"):
    """Evaluate exactly the JSON Schema vocabulary used here. Reject new keywords."""
    allowed = {"$schema", "$defs", "$ref", "type", "const", "enum", "minimum", "pattern",
               "required", "additionalProperties", "properties", "items", "uniqueItems"}
    require(not rule.keys() - allowed, f"{path}: unsupported schema keyword")
    if "$ref" in rule:
        ref = rule["$ref"]
        require(len(rule) == 1 and ref.startswith("#/$defs/"), "Unsupported schema reference")
        return enforce(value, SCHEMA["$defs"][ref.split("/")[-1]], path)
    kinds = {dict: "object", list: "array", str: "string", int: "integer", type(None): "null"}
    if "type" in rule:
        expected = rule["type"]
        require(kinds.get(type(value)) in (expected if isinstance(expected, list) else [expected]),
                f"{path}: incorrect type")
    if "const" in rule:
        require(canonical(value) == canonical(rule["const"]), f"{path}: incorrect constant")
    if "enum" in rule:
        require(value in rule["enum"], f"{path}: invalid enum")
    if "minimum" in rule:
        require(value >= rule["minimum"], f"{path}: below minimum")
    if "pattern" in rule and value is not None:
        require(re.fullmatch(rule["pattern"], value), f"{path}: invalid format")
    if "properties" in rule:
        require(rule["additionalProperties"] is False and
                set(rule["required"]) <= value.keys() <= rule["properties"].keys(),
                f"{path}: missing or unexpected fields")
        for key, child in value.items():
            enforce(child, rule["properties"][key], f"{path}.{key}")
    if "items" in rule:
        for child in value:
            enforce(child, rule["items"], f"{path}[]")
        if rule.get("uniqueItems"):
            require(len(value) == len(set(value)), f"{path}: duplicates")


def chart_identity(revision):
    require(re.fullmatch("[0-9a-f]{40}", revision), "Invalid Git revision")

    def blob(name):
        return subprocess.check_output(["git", "show", f"{revision}:{CHART}/{name}"])

    # Read committed objects. Windows checkout line endings must not affect identity.
    tree = subprocess.check_output(["git", "rev-parse", f"{revision}:{CHART}"], text=True).strip()
    meta = blob("Chart.yaml").decode()
    name, = re.findall(r"^name: *(\S+) *$", meta, re.M)
    version, = re.findall(r"^version: *(\S+) *$", meta, re.M)
    files = dict(base="values.yaml", dev="values-dev.yaml", prod="values-prod.yaml",
                 exporter="values-loan-export-prod.yaml")
    return dict(chart=dict(name=name, version=version, path=CHART, gitTree=tree),
                configuration={k + "ValuesSha256": sha(blob(v)) for k, v in files.items()})


def report_names(plan):
    names = {"source-secrets.txt"}
    names.update(s + "-dependencies.txt" for s in plan["test"])
    if "loan-export" in plan["test"] and "loan-service" not in plan["test"]:
        names.add("exporter-shared.txt")
    for service in plan["build"]:
        names.update(f"{service}-{suffix}.txt" for suffix in ("dockerfile", "scan", "secrets"))
    return names


def validate_plan(plan):
    require(plan["deferred"] is False and type(plan["helm"]) is bool, "Deferred or invalid selection")
    require(re.fullmatch("[0-9a-f]{40}", plan["head"]), "Invalid candidate revision")
    for field in ("build", "test"):
        require(plan[field] == sorted(set(plan[field])) and set(plan[field]) <= set(TARGETS),
                "Duplicate or unknown selection")
    require(set(plan["build"]) <= set(plan["test"]), "Build without selected tests")


def validate(manifest):
    enforce(manifest)
    changed = manifest["changedComponents"]
    require(changed == sorted(changed), "Unsorted component set")
    for service, entry in manifest["components"].items():
        repo, tag = identity(service, entry["sourceRevision"])
        require((entry["repository"], entry["tag"]) == (repo, tag) and
                entry["imageRef"] == f"{REGISTRY}/{repo}@{entry['manifestDigest']}" and
                entry["manifestDigest"] != entry["configDigest"], "Invalid image identity")
        require(entry["eligibleEnvironments"] == (["PROD"] if service == "loan-export"
                                                  else ["DEV", "PROD"]), "Invalid eligibility")
        if service in changed:
            require(entry["sourceRevision"] == manifest["candidateRevision"] and
                    entry["publication"]["jenkins"] == manifest["jenkins"] and
                    entry["security"]["evidenceSha256"] == manifest["verificationSha256"],
                    "Conflicting publication provenance")


def component(row, image, revision, build, security):
    service = row["service"]
    repo, tag = identity(service, revision)
    require(set(row) == {"commit", "service", "tag", "digest", "configDigest"} and
            row["commit"] == revision and row["tag"] == f"{REGISTRY}/{repo}:{tag}" and
            isinstance(row["configDigest"], str), "Unexpected publication row")
    verify(image, REGISTRY.split(".")[0], repo, tag, row["digest"], row["configDigest"])
    return dict(sourceRevision=revision, repository=repo, tag=tag, manifestDigest=row["digest"],
                configDigest=row["configDigest"], imageRef=f"{REGISTRY}/{repo}@{row['digest']}",
                eligibleEnvironments=["PROD"] if service == "loan-export" else ["DEV", "PROD"],
                publication=dict(jenkins=build, recordSha256=checksum(row)),
                security=dict(gate="PASSED", evidenceSha256=security))


def generate(receipt, previous):
    """State management authenticates the parent; replay every verified image response."""
    plan = receipt["selection"]
    validate_plan(plan)
    expected = plan["build"]
    require(expected or plan["helm"], "No release change")
    if previous is None:
        require(plan["base"] is None and expected == sorted(TARGETS), "Incomplete initial release")
    else:
        validate(previous)
        require(receipt["build"] > previous["jenkins"]["build"], "Non-increasing build number")
        require(plan["base"] is not None and receipt["security"].get("selectionSha256") == checksum(plan),
                "Missing or changed publication selection")
    evidence = receipt["security"]
    require(evidence["checks"] == dict.fromkeys(report_names(plan), 0) and
            evidence["trivy"]["Version"] and evidence["trivy"]["VulnerabilityDB"]["UpdatedAt"],
            "Incomplete or failed security evidence")
    security = checksum(evidence)
    rows = receipt["rows"]
    require(sorted(r["service"] for r in rows) == expected and
            sorted(receipt["images"]) == expected, "Duplicate, missing or unexpected publication")
    build = dict(job=JOB, build=receipt["build"])
    entries = previous["components"].copy() if previous else {}
    for row in rows:
        s = row["service"]
        entries[s] = component(row, receipt["images"][s], plan["head"], build, security)
    result = dict(schemaVersion=1, candidateRevision=plan["head"], jenkins=build,
                  previousManifestSha256=checksum(previous) if previous else None,
                  changedComponents=expected, components=entries, loanExporterPromotion=PROMOTION.copy(),
                  verificationSha256=security, **receipt["deployment"])
    validate(result)
    return result


def bootstrap(source):
    for name, digest in PINS.items():
        require(sha((source / name).read_bytes()) == digest, f"Build 12 evidence changed: {name}")
    ledger = [parse(line) for line in (source / "release.jsonl").read_bytes().splitlines()]
    selection = parse((source / "selection.json").read_bytes())
    ecr = parse((source / "verified-ecr.json").read_bytes())
    archived = parse((source / "jenkins.json").read_bytes())
    job, = archived["matching_builds"]
    require(job["build"] == ecr["build"] == 12 and job["result"] == "SUCCESS" and
            job["head"] == ecr["revision"] == selection["head"] == archived["publishing_baseline"] == SEED
            and job["selection"] == selection and job["release"] == ledger and
            job["trivy"] == parse((source / "trivy-version.json").read_bytes()) and
            job["credentials_cleaned"] and job["scm_triggered"], "Untrusted Build 12")
    require(sorted(i["service"] for i in ecr["images"]) == sorted(TARGETS), "ECR inventory")
    images = {}
    for row in ledger:
        service = row["service"]
        proof, = [i for i in ecr["images"] if i["service"] == service]
        tag = row["tag"].rsplit(":", 1)[1]
        require(proof["immutable"] is True and proof["tag"] == row["tag"] and
                proof["manifest"] == job["images"][service] == row["digest"] and
                proof["config"] == row["configDigest"] and [tag, row["digest"]] in job["pushes"],
                "Conflicting ECR proof")
        images[service] = dict(registryId=REGISTRY.split(".")[0],
                               repositoryName=proof["tag"].split("/")[1].split(":")[0],
                               imageId=dict(imageTag=tag, imageDigest=proof["manifest"]),
                               imageManifestMediaType=proof["media_type"],
                               imageManifest=(source / f"{service}.manifest.json").read_bytes().decode())
    receipt = dict(build=12, selection=selection, deployment=chart_identity(SEED), rows=ledger,
                   images=images, security=dict(checks=job["checks"], trivy=job["trivy"]))
    return generate(receipt, None), receipt


def artifacts(manifest):
    validate(manifest)
    return {"release-manifest.json": canonical(manifest),
            "release-manifest.sha256": (checksum(manifest) + "  release-manifest.json\n").encode()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify the original Build 12 bundle offline")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    candidate, receipt = bootstrap(args.source)
    args.output.mkdir(parents=True, exist_ok=True)
    files = {**artifacts(candidate), "verification.json": canonical(receipt),
             "release-manifest.schema.json": Path(__file__).with_name("release-manifest.schema.json").read_bytes()}
    names = sorted([*PINS, *(f"{s}.manifest.json" for s in TARGETS)])
    files["input-checksums.sha256"] = "".join(
        f"{sha((args.source / name).read_bytes())}  {name}\n" for name in names).encode()
    for name, data in files.items():
        dest = args.output / name
        if dest.exists():
            require(dest.read_bytes() == data, f"Refusing to overwrite {dest}")
        else:
            dest.write_bytes(data)
    print(checksum(candidate))
