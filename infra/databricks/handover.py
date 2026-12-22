"""Prepare a fresh workspace deployment or a strictly isolated recovery. No job execution."""
import argparse
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
FILES = {
    "validate_loan_export": "validate-daily-loan-export.py",
    "process_bronze_silver": "libraflow-bronze-silver.py",
    "process_gold": "libraflow-silver-gold.py",
}
LIMIT = 8 * 1024 * 1024


def check(condition, message):
    if not condition:
        raise ValueError(message)


def recovery_path(schema):
    check(re.fullmatch(r"recovery_[a-z0-9_]{6,48}", schema), "Use a dedicated recovery_<identifier> schema")
    return f"/Volumes/workspace/{schema}/raw"


def plan(folder, recipient, schema=None, dashboard=None):
    check(re.fullmatch(r"/(?:Users|Shared)/[a-zA-Z0-9_@./-]+", folder)
          and all(x not in ("", ".", "..") for x in folder.split("/")[1:]), "Invalid workspace folder")
    check(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", recipient), "Supply an approved notification address")
    job = json.loads((HERE / "libraflow-loan-report-job.json").read_text())["new_settings"]
    job.pop("parent_path", None)
    job.pop("format", None)
    job["email_notifications"]["on_failure"] = [recipient]
    job["name"] = "LibraFlow daily report" if schema is None else "LibraFlow " + schema
    if schema is not None:
        recovery_path(schema)
        job["parameters"].append({"name": "verify_complete_date", "default": "true"})
        check(not dashboard, "Recovery cannot refresh a published dashboard")
        job["tasks"] = [t for t in job["tasks"] if t["task_key"] in FILES]
    else:
        check(dashboard and re.fullmatch("[0-9a-f]{32}", dashboard), "Supply the newly created dashboard ID")
    notebooks = {}
    for task in job["tasks"]:
        key = task["task_key"]
        if key == "refresh_daily_report_dashboard":
            task["dashboard_task"]["dashboard_id"] = dashboard
            continue
        source = (HERE / FILES[key]).read_text(encoding="utf-8")
        if schema is not None:
            # The Bronze notebook splits its volume path across adjacent literals.
            source = source.replace("/Volumes/workspace/default/", f"/Volumes/workspace/{schema}/")
            source = source.replace("libraflow_checkpoint1/loans/", "raw/loans/")
            source = source.replace("workspace.default.", f"workspace.{schema}.")
            check(all(x not in source for x in ("workspace.default", "workspace/default", "libraflow_checkpoint1")),
                  "Live reference remains in isolated notebook")
            if key != "process_gold":
                check(f"/Volumes/workspace/{schema}/" in source and "raw/loans/" in source, "Unexpected volume")
        compile(source, FILES[key], "exec")
        notebooks[key] = source
        task["notebook_task"]["notebook_path"] = f"{folder}/{key}"
    check(set(notebooks) == set(FILES), "Incomplete notebook graph")
    return job, notebooks


def validate_manifest(rows):
    check(isinstance(rows, list) and rows, "Empty replay manifest")
    last = ""
    for row in rows:
        day = row["export_date"]
        check(date.fromisoformat(day).isoformat() == day and last < day < datetime.now(ZoneInfo("Asia/Dhaka")).date().isoformat(),
              "Supply unique, ascending, closed Dhaka dates")
        last = day
        check(re.fullmatch("loans/date=" + day + r"/loans-(daily|[a-f0-9]{12})\.jsonl", row["key"]), "Wrong raw object")
        check(isinstance(row["version"], str) and row["version"].strip() not in ("", "null"), "Pin an S3 version")
        check(re.fullmatch("[0-9a-f]{64}", row["sha256"]), "Expected SHA-256")
        for key in ("bytes", "expected_rows", "borrows", "returns"):
            check(type(row[key]) is int and row[key] >= 0, "Invalid count")
        check(row["bytes"] <= LIMIT, "File exceeds validator limit")


def stage(rows, schema, s3, files, bucket, owner):
    volume = recovery_path(schema)
    validate_manifest(rows)
    requests = []
    for row in rows:
        obj = s3.get_object(Bucket=bucket, ExpectedBucketOwner=owner, Key=row["key"], VersionId=row["version"])
        with obj["Body"] as body:
            payload = body.read(LIMIT + 1)
        check(obj["VersionId"] == row["version"] and len(payload) == row["bytes"]
              and sha256(payload).hexdigest() == row["sha256"]
              and len(payload.splitlines()) == row["expected_rows"], "Retained input differs from manifest")
        directory = volume + "/loans/date=" + row["export_date"]
        path = directory + "/loans-daily.jsonl"
        files.create_directory(directory)
        files.upload(path, BytesIO(payload), overwrite=False)
        with files.download(path).contents as stream:
            check(stream.read(LIMIT + 1) == payload, "Volume readback mismatch")
        params = {k: str(row[k]) for k in ("export_date", "sha256", "expected_rows", "borrows", "returns")}
        params.update(export_path=path, verify_complete_date="true")
        requests.append({"job_parameters": params})
    return requests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("prepare")
    create.add_argument("--folder", required=True)
    create.add_argument("--recipient", required=True)
    group = create.add_mutually_exclusive_group(required=True)
    group.add_argument("--schema")
    group.add_argument("--dashboard")
    create.add_argument("--output", type=Path, required=True)
    replay = commands.add_parser("stage")
    for name in ("schema", "aws-profile", "region", "bucket", "owner", "workspace-profile"):
        replay.add_argument("--" + name, required=True)
    replay.add_argument("--manifest", type=Path, required=True)
    replay.add_argument("--write-recovery-volume", action="store_true")
    args = parser.parse_args()
    if args.command == "prepare":
        job, notebooks = plan(args.folder, args.recipient, args.schema, args.dashboard)
        out = args.output.resolve()
        check(HERE.parents[1] not in out.parents and out != HERE.parents[1], "Use a new private folder outside Git")
        out.mkdir(mode=0o700)
        for name, source in notebooks.items():
            (out / (name + ".py")).write_text(source, encoding="utf-8", newline="\n")
        (out / "job.json").write_text(json.dumps(job, indent=2), encoding="utf-8")
        return
    rows = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    recovery_path(args.schema)
    validate_manifest(rows)
    check(re.fullmatch(r"[0-9]{12}", args.owner), "Expected AWS account number")
    if not args.write_recovery_volume:
        print(f"Validated {len(rows)} manifest entries offline. No files transferred.")
        return
    import boto3
    from databricks.sdk import WorkspaceClient
    s3 = boto3.Session(profile_name=args.aws_profile, region_name=args.region).client("s3")
    client = WorkspaceClient(profile=args.workspace_profile)
    print(json.dumps(stage(rows, args.schema, s3, client.files, args.bucket, args.owner), indent=2))


if __name__ == "__main__":
    main()
