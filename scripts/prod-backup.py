#!/usr/bin/env python3
"""Collect protected LibraFlow PROD recovery inputs and upload a sealed archive."""

import argparse
import base64
from contextlib import closing
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo


ACCOUNT = "072262450408"
BUCKET = "trainee-30260-libraflow-s3-backup"
REGION = "us-east-2"
NAMESPACE = "libraflow-prod"
KUBECONFIG = "/etc/rancher/k3s/k3s.yaml"
CHECKPOINT = "libraflow-loan-export-state"
EXPORTER = "libraflow-loan-export"
BACKUPS = Path("/var/lib/libraflow/backups")
PENDING_RELEASE = Path("/var/lib/libraflow/deployments/pending.json")
MAX_BYTES = 512 * 1024 * 1024
UPLOAD_TYPE = "application/x-tar"
GRANT_PORT = 16628
ARCHIVE_NAME = re.compile(r"libraflow-prod-\d{8}T\d{6}Z-[a-f0-9]{8}\.tar")


class BackupError(Exception):
    """An operator-visible failure without database tool output or credentials."""


def run(label, command, *, stdin=None, output=None):
    try:
        result = subprocess.run(command, stdin=stdin, stdout=output or subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=95)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BackupError(f"{label} failed ({type(error).__name__}).") from None
    if result.returncode:
        raise BackupError(f"{label} exited {result.returncode}; credential-sensitive tool output suppressed.")
    return result.stdout


def kube(*args):
    return ["kubectl", "--kubeconfig", KUBECONFIG, "--namespace", NAMESPACE, *args]


def get(*args):
    return json.loads(run(f"Read Kubernetes {args[0]}", kube("get", *args, "-o", "json")))


def db_command(service, *args, input_archive=False):
    stdin_flag = ["-i"] if input_archive else []
    return kube("exec", *stdin_flag, f"libraflow-{service}-0", "-c", service, "--", "timeout", "80", *args)


def dump(path, command):
    with path.open("xb") as output:
        run(f"Create {path.name}", command, output=output)
    if path.stat().st_size == 0:
        raise BackupError(f"{path.name} is empty.")


def postgres(directory):
    prefix = ("env", "PGOPTIONS=-c default_transaction_read_only=on")
    globals_file = directory / "postgres-roles.sql"
    dump(globals_file, db_command("postgres", *prefix, "pg_dumpall", "--roles-only", "--no-role-passwords", "--no-comments", "-w", "-U", "postgres"))
    roles = globals_file.read_text(encoding="utf-8")
    if any(f"CREATE ROLE {role};" not in roles for role in ("libra_users", "libra_loans", "libra_loan_export")):
        raise BackupError("The PostgreSQL roles backup is missing an expected application role.")
    if re.search(r"\bPASSWORD\s+'", roles, re.IGNORECASE):
        raise BackupError("Unexpected role password in logical PostgreSQL globals.")
    for name in ("users_db", "loans_db"):
        archive = directory / f"postgres-{name}.dump"
        dump(archive, db_command("postgres", *prefix, "pg_dump", "-w", "-U", "postgres", "--format=custom",
                                 "--compress=1", "--lock-wait-timeout=5s", "--dbname", name))
        with archive.open("rb") as source:
            toc = run(f"Validate {archive.name}", db_command("postgres", "pg_restore", "--list", input_archive=True), stdin=source)
        if b"TABLE DATA" not in toc:
            raise BackupError(f"{archive.name} contains no PostgreSQL table data entries.")


MONGO_DUMP = r'''
set -eu
umask 077
config=$(mktemp /dev/shm/libraflow-dump.XXXXXX)
trap 'rm -f -- "$config"' EXIT HUP INT TERM
mongosh --quiet --nodb --eval 'const password = process.env.MONGO_INITDB_ROOT_PASSWORD; if (!password) quit(2); print(JSON.stringify({password}));' > "$config"
GOMAXPROCS=1 mongodump --config "$config" --host 127.0.0.1 --username "$MONGO_INITDB_ROOT_USERNAME" \
  --authenticationDatabase admin --numParallelCollections 1 --db "$1" --archive --gzip
'''


def validate_mongo_archive(archive):
    with gzip.open(archive, "rb") as data:
        if data.read(4) != bytes.fromhex("6de29981"):
            raise BackupError(f"{archive.name} has an invalid MongoDB archive header.")
        # Read through gzip CRC and length validation without retaining the BSON contents.
        while data.read(1024 * 1024):
            pass


def mongo(directory):
    for name in ("books_db", "notifications_db"):
        archive = directory / f"mongo-{name}.archive.gz"
        dump(archive, db_command("mongodb", "sh", "-c", MONGO_DUMP, "backup", name))
        validate_mongo_archive(archive)


def write_json(path, data):
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, indent=2, sort_keys=True)
        output.write("\n")


def rabbitmq(directory):
    raw = run("Export RabbitMQ definitions", db_command("rabbitmq", "env", "RABBITMQ_CTL_ERL_ARGS=+S 1:1 +A 1",
                                                        "rabbitmqctl", "--quiet", "export_definitions", "-"))
    definitions = json.loads(raw)
    # These are the current application's topology and permissions. User hashes and
    # runtime parameters such as shovel/federation URIs never enter the archive.
    keys = ("vhosts", "permissions", "topic_permissions", "queues", "exchanges", "bindings", "policies")
    safe = {key: definitions.get(key, []) for key in keys}
    if not safe["vhosts"] or not safe["queues"] or not any(queue.get("durable") for queue in safe["queues"]):
        raise BackupError("RabbitMQ definitions do not include the expected durable topology.")
    queue_arguments = ({}, {"x-queue-type": "classic"})
    if (safe["policies"] or definitions.get("parameters")
            or any(queue.get("arguments", {}) not in queue_arguments for queue in safe["queues"])
            or any(item.get("arguments") for key in ("exchanges", "bindings") for item in safe[key])):
        raise BackupError("RabbitMQ topology changed; review policies and arguments for credential-bearing settings.")
    write_json(directory / "rabbitmq-definitions.json", safe)


def sqlite_snapshot(source, target):
    expires = time.monotonic() + 20

    def progress(_status, _remaining, _total):
        if time.monotonic() >= expires:
            raise BackupError("The online SQLite backup exceeded 20 seconds.")

    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as original:
        with closing(sqlite3.connect(target)) as copy:
            original.backup(copy, pages=128, progress=progress, sleep=0.05)
            if copy.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
                raise BackupError("The checkpoint snapshot could not be sealed as one database file.")
            if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise BackupError("The checkpoint snapshot failed SQLite integrity_check.")
            settings = dict(copy.execute("SELECT key,value FROM settings WHERE key IN ('first_date','next_date')"))
            pending = copy.execute("SELECT COUNT(*) FROM runs WHERE complete = 0").fetchone()[0]
    if not {"first_date", "next_date"}.issubset(settings):
        raise BackupError("The checkpoint snapshot lacks its initial and next dates.")
    return {**settings, "pending_runs": pending}


def exporter_guard(seconds=600, *, at=None):
    """Require an idle exporter and enough room before its next live schedule."""
    cron = get("cronjob", EXPORTER)
    status = cron.get("status", {})
    spec = cron["spec"]
    def exporter_job(job):
        pod = job.get("spec", {}).get("template", {}).get("spec", {})
        return (job["metadata"]["name"].startswith(EXPORTER+"-")
                or pod.get("serviceAccountName") == EXPORTER
                or any(o.get("kind") == "CronJob" and o.get("name") == EXPORTER
                       for o in job["metadata"].get("ownerReferences", [])))

    active = status.get("active") or any(
        job.get("status", {}).get("active", 0) or
        not any(c.get("type") in ("Complete", "Failed") and c.get("status") == "True"
                for c in job.get("status", {}).get("conditions", []))
        for job in get("jobs")["items"] if exporter_job(job)
    )
    if active:
        raise BackupError("The loan exporter has active or unfinished work.")
    if spec.get("suspend") or spec.get("concurrencyPolicy") != "Forbid" or not spec.get("timeZone"):
        raise BackupError("Unexpected loan exporter scheduling configuration.")
    schedule = re.fullmatch(r"([0-5]?\d) ([01]?\d|2[0-3]) \* \* (\*|1-5)", spec["schedule"])
    deadline = spec.get("startingDeadlineSeconds")
    if not schedule or type(deadline) is not int or not 0 < deadline <= 86400:
        raise BackupError("Cannot establish the next loan exporter dispatch.")
    zone = ZoneInfo(spec["timeZone"])
    current = (at or datetime.now(timezone.utc)).astimezone(zone)
    previous = status.get("lastScheduleTime")
    last = datetime.fromisoformat(previous) if previous else None
    minute, hour, days = schedule.groups()
    for offset in range(-1, 8):
        day = current + timedelta(days=offset)
        if days == "1-5" and day.weekday() >= 5:
            continue
        due = day.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
        if due <= current < due + timedelta(seconds=deadline) and (last is None or last < due):
            raise BackupError("The scheduled loan exporter can still be dispatched.")
        if current < due <= current + timedelta(seconds=seconds):
            raise BackupError("The next loan exporter launch is too close for this operation.")
    return cron


def checkpoint(directory, cron):
    claim = get("pvc", CHECKPOINT)
    pv = get("pv", claim["spec"]["volumeName"])
    volume = pv["spec"].get("hostPath") or pv["spec"].get("local")
    if not volume or claim["status"]["phase"] != "Bound":
        raise BackupError("The checkpoint claim must be a bound local volume.")
    pod = cron["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod["containers"][0]
    mount = next(item["mountPath"] for item in container["volumeMounts"] if item["name"] == "checkpoint")
    mounted = next(item for item in pod["volumes"] if item["name"] == "checkpoint")
    if mounted["persistentVolumeClaim"]["claimName"] != CHECKPOINT:
        raise BackupError("The exporter is using an unexpected checkpoint claim.")
    state = next(item["value"] for item in container["env"] if item["name"] == "EXPORT_STATE_DIR")
    relative = PurePosixPath(state).relative_to(PurePosixPath(mount))
    if ".." in relative.parts:
        raise BackupError("The checkpoint location escapes its PVC.")
    return sqlite_snapshot(Path(volume["path"]) / relative / "checkpoint.sqlite3", directory / "exporter-checkpoint.sqlite3")


def config_references(spec):
    references = set()
    for volume in spec.get("volumes", []):
        for kind, name_key in (("secret", "secretName"), ("configMap", "name"), ("persistentVolumeClaim", "claimName")):
            if kind in volume:
                references.add((kind, volume[kind][name_key]))
    for container in spec.get("initContainers", []) + spec.get("containers", []):
        for env in container.get("env", []):
            for ref, kind in (("secretKeyRef", "secret"), ("configMapKeyRef", "configMap")):
                if ref in env.get("valueFrom", {}):
                    references.add((kind, env["valueFrom"][ref]["name"]))
    return [{"kind": kind, "name": name} for kind, name in sorted(references)]


def recovery_metadata(cron, state):
    helm = ["env", "HELM_DRIVER=configmap", "helm", "list", "--kubeconfig", KUBECONFIG, "-n", NAMESPACE,
            "--filter", "^libraflow$", "--output", "json"]
    releases = json.loads(run("Read Helm release metadata", helm))
    if len(releases) != 1 or releases[0]["status"] != "deployed":
        raise BackupError("Expected one deployed LibraFlow release in Helm ConfigMap storage.")
    workload_specs = []
    for workload in get("deployments,statefulsets")["items"] + [cron]:
        spec = workload["spec"]
        if workload["kind"] == "CronJob":
            spec = spec["jobTemplate"]["spec"]
        pod = spec["template"]["spec"]
        workload_specs.append({"kind": workload["kind"], "name": workload["metadata"]["name"],
                               "images": {c["name"]: c["image"] for c in pod.get("initContainers", []) + pod["containers"]},
                               "references": config_references(pod)})
    pods = [{"name": item["metadata"]["name"],
             "image_ids": {container["name"]: container["imageID"] for container in item["status"].get("containerStatuses", [])}}
            for item in get("pods")["items"] if item["status"]["phase"] == "Running"]
    volumes = [{"name": claim["metadata"]["name"], "volume": claim["spec"].get("volumeName"),
                "storage_class": claim["spec"].get("storageClassName"), "phase": claim["status"]["phase"]}
               for claim in get("pvc")["items"]]
    date = datetime.now(timezone.utc).isoformat()
    return {"captured_utc": date, "aws": {"account": ACCOUNT, "region": REGION, "instance": "i-0f1a37f32f9de0575"},
            "namespace": NAMESPACE, "k3s_api": KUBECONFIG, "helm": {k: releases[0][k] for k in ("name", "revision", "status", "chart", "app_version")},
            "repository_inputs": ["infra/terraform/aws/prod", "helm/libraflow", "helm/libraflow/values-prod.yaml",
                                  "helm/libraflow/values-loan-export-prod.yaml", "docs/loan-export.md"],
            "parameter_paths": ["/trainee-30260/libraflow/prod/kubernetes/", "/trainee-30260/libraflow/databricks-token"],
            "workload_specs": workload_specs, "running_pod_image_ids": pods, "claims": volumes, "exporter_checkpoint": state}


def digest(path):
    with path.open("rb") as data:
        checksum = hashlib.file_digest(data, "sha256").hexdigest()
    return {"bytes": path.stat().st_size, "sha256": checksum}


def archive_backup(directory, target):
    members = sorted(directory.iterdir())
    artifacts = [{"name": path.name, **digest(path)} for path in members]
    if not all(0 < item["bytes"] <= MAX_BYTES for item in artifacts) or sum(item["bytes"] for item in artifacts) >= MAX_BYTES:
        raise BackupError("Backup artifacts are empty or exceed the archive size budget.")
    manifest = {"format": 1, "created_utc": datetime.now(timezone.utc).isoformat(), "artifacts": artifacts}
    manifest_path = directory / "manifest.json"
    write_json(manifest_path, manifest)
    with tarfile.open(target, "x") as archive:
        for path in [*members, manifest_path]:
            archive.add(path, arcname=path.name, recursive=False)
    measurement = digest(target)
    if measurement["bytes"] > MAX_BYTES:
        raise BackupError("Archive exceeds its size budget.")
    return {"archive": target.name, **measurement, "manifest": manifest}


def collect(publish=None):
    import fcntl
    import resource

    require_prod_host()
    os.umask(0o077)
    exporter_guard()
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    if BACKUPS.is_symlink() or BACKUPS.stat().st_uid != 0 or BACKUPS.stat().st_mode & 0o077:
        raise BackupError("The backup staging directory must be private and owned by root.")
    if shutil.disk_usage(BACKUPS).free < 3 * MAX_BYTES:
        raise BackupError("Insufficient free disk for a bounded backup and its archive.")
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_BYTES, MAX_BYTES))
    archive_name = f"libraflow-prod-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}.tar"
    fd = os.open(BACKUPS / ".collect.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        info = os.fstat(lock.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600:
            raise BackupError("The shared backup lock must be a private root-owned file.")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BackupError("Another backup collection is active.") from None
        if publish is not None and os.path.lexists(PENDING_RELEASE):
            raise BackupError("A pending PROD release must be reconciled before the scheduled backup.")
        with tempfile.TemporaryDirectory(dir=BACKUPS, prefix="collect-") as work:
            stage = Path(work)
            data = stage / "data"
            data.mkdir()
            postgres(data)
            mongo(data)
            rabbitmq(data)
            cron = exporter_guard(60)
            state = checkpoint(data, cron)
            write_json(data / "recovery.json", recovery_metadata(cron, state))
            receipt = archive_backup(data, stage / archive_name)
            if publish is None:
                # Publish only the complete archive. Hard-link creation fails if the name exists.
                os.link(stage / archive_name, BACKUPS / archive_name)
            else:
                receipt = publish(stage / archive_name, receipt)
    print(json.dumps(receipt))


def upload_headers(measurement):
    checksum = base64.b64encode(bytes.fromhex(measurement["sha256"])).decode("ascii")
    return {"Content-Length": str(measurement["bytes"]), "Content-Type": UPLOAD_TYPE, "If-None-Match": "*",
            "x-amz-checksum-sha256": checksum, "x-amz-expected-bucket-owner": ACCOUNT, "x-amz-server-side-encryption": "AES256"}


def object_key(name):
    if not ARCHIVE_NAME.fullmatch(name):
        raise BackupError("Expected a timestamped LibraFlow PROD archive name.")
    return f"prod/libraflow/{name}"


def publish_scheduled(path, measurement):
    """Use the node role and verify the uploaded version before reporting success."""
    scope = ["--region", REGION, "--output", "json", "--no-cli-pager", "--bucket", BUCKET,
             "--key", object_key(path.name), "--expected-bucket-owner", ACCOUNT]
    checksum = upload_headers(measurement)["x-amz-checksum-sha256"]
    put = json.loads(run("Upload scheduled backup", ["aws", "s3api", "put-object", *scope,
                         "--body", str(path), "--if-none-match", "*", "--checksum-sha256", checksum,
                         "--content-type", UPLOAD_TYPE, "--server-side-encryption", "AES256"]))
    version = put.get("VersionId")
    if not version or version == "null" or put.get("ChecksumSHA256") != checksum:
        raise BackupError("S3 did not return the uploaded backup version and checksum.")

    # The node can read the current object. Require S3 to identify it as the version just written.
    readback = path.with_name("s3-readback.tar")
    stored = json.loads(run("Read the scheduled backup object", ["aws", "s3api", "get-object", *scope,
                            "--checksum-mode", "ENABLED", str(readback)]))
    if (stored.get("VersionId") != version or stored.get("ChecksumSHA256") != checksum
            or stored.get("ServerSideEncryption") != "AES256" or stored.get("ContentLength") != measurement["bytes"]
            or digest(readback) != {"bytes": measurement["bytes"], "sha256": measurement["sha256"]}):
        raise BackupError("Stored backup version, encryption, size or SHA-256 failed verification.")

    # Check for exporter activity again before reporting the scheduled backup as successful.
    exporter_guard(60)
    return {**measurement, "bucket": BUCKET, "key": object_key(path.name), "version_id": version,
            "encryption": "AES256", "verified_utc": datetime.now(timezone.utc).isoformat()}


def require_prod_host():
    if os.geteuid() != 0 or socket.gethostname().split(".", 1)[0] != "ip-10-60-1-197":
        raise BackupError("Run only in the authorized root shell on the verified PROD node.")


def receive_grant():
    with socket.socket() as listener:
        if os.name == "posix":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", GRANT_PORT))
        listener.listen(1)
        listener.settimeout(60)
        print("Waiting for the upload grant through the SSM loopback tunnel.", flush=True)
        connection, _ = listener.accept()
        with connection, connection.makefile("rb") as stream:
            connection.settimeout(10)
            value = stream.readline(8193)
            if len(value) > 8192 or not value.endswith(b"\n"):
                raise BackupError("The upload grant was incomplete.")
            connection.sendall(b"accepted\n")
    return value.decode("ascii").strip()


def upload(name):
    os.umask(0o077)
    require_prod_host()
    key = object_key(name)
    target = BACKUPS / name
    if target.is_symlink() or not target.is_file() or target.stat().st_uid != 0 or target.stat().st_mode & 0o077:
        raise BackupError("The backup archive must be private and owned by root.")
    parsed = urlsplit(receive_grant())
    host = f"{BUCKET}.s3.{REGION}.amazonaws.com"
    options = parse_qs(parsed.query)
    if (parsed.scheme != "https" or parsed.netloc != host or parsed.path != f"/{key}" or parsed.fragment
            or options.get("X-Amz-Algorithm") != ["AWS4-HMAC-SHA256"]
            or not 1 <= int(options.get("X-Amz-Expires", [0])[0]) <= 600):
        raise BackupError("The upload grant must target the exact backup object and expire within ten minutes.")
    headers = upload_headers(digest(target))
    required = {"host", *(name.lower() for name in headers)}
    if set(options.get("X-Amz-SignedHeaders", [""])[0].split(";")) != required:
        raise BackupError("The upload grant did not sign all required request headers.")
    client = http.client.HTTPSConnection(host, timeout=60)
    try:
        with target.open("rb") as body:
            client.request("PUT", f"{parsed.path}?{parsed.query}", body=body, headers=headers)
            response = client.getresponse()
            if response.status != 200:
                raise BackupError(f"S3 returned HTTP {response.status}. Verify the destination before retrying.")
            if response.getheader("x-amz-checksum-sha256") != headers["x-amz-checksum-sha256"]:
                raise BackupError("S3 did not return the signed checksum. Verify the destination before retrying.")
    finally:
        client.close()
    print(json.dumps({"uploaded_key": key, "status": "uploaded; verify readback from Windows"}))


def receipt(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    object_key(data["archive"])
    if (type(data["bytes"]) is not int or not 0 < data["bytes"] <= MAX_BYTES
            or not re.fullmatch(r"[a-f0-9]{64}", data["sha256"])):
        raise BackupError("The archive size or SHA-256 in the receipt is invalid.")
    return data


def s3_client():
    import boto3
    from botocore.config import Config

    session = boto3.Session(profile_name="libraflow", region_name=REGION)
    if session.client("sts").get_caller_identity()["Account"] != ACCOUNT:
        raise BackupError("The AWS profile is outside the LibraFlow account.")
    return session.client("s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))


def bucket_settings(client):
    scope = {"Bucket": BUCKET, "ExpectedBucketOwner": ACCOUNT}
    head = client.head_bucket(**scope)
    if head["ResponseMetadata"]["HTTPHeaders"].get("x-amz-bucket-region") != REGION:
        raise BackupError("The backup bucket is outside the approved AWS region.")
    public = client.get_public_access_block(**scope)["PublicAccessBlockConfiguration"]
    ownership = client.get_bucket_ownership_controls(**scope)["OwnershipControls"]["Rules"]
    encryption = client.get_bucket_encryption(**scope)["ServerSideEncryptionConfiguration"]["Rules"]
    versioning = client.get_bucket_versioning(**scope).get("Status")
    bucket_arn = f"arn:aws:s3:::{BUCKET}"
    policy = json.loads(client.get_bucket_policy(**scope)["Policy"])
    expected_policy = {"Sid": "RequireTLS", "Effect": "Deny", "Principal": "*", "Action": "s3:*",
                       "Resource": [bucket_arn, bucket_arn + "/*"], "Condition": {"Bool": {"aws:SecureTransport": "false"}}}
    if (not all(public.get(key) for key in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets"))
            or ownership != [{"ObjectOwnership": "BucketOwnerEnforced"}]
            or versioning != "Enabled"
            or len(encryption) != 1 or encryption[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"] != "AES256"
            or policy.get("Statement") != [expected_policy]):
        raise BackupError("The backup bucket requires public access blocked, bucket-owner control, versioning, SSE-S3, and the TLS-only policy.")
    return {"public_access_block": public, "ownership": "BucketOwnerEnforced", "versioning": versioning,
            "encryption": "AES256", "tls_only_policy": True}


def sign_upload(client, measurement):
    params = {"Bucket": BUCKET, "Key": object_key(measurement["archive"]), "ExpectedBucketOwner": ACCOUNT,
              "ContentLength": measurement["bytes"], "ContentType": UPLOAD_TYPE, "IfNoneMatch": "*",
              "ChecksumSHA256": upload_headers(measurement)["x-amz-checksum-sha256"], "ServerSideEncryption": "AES256"}
    return client.generate_presigned_url("put_object", Params=params, ExpiresIn=600)


def send_grant(client, measurement):
    bucket_settings(client)
    url = sign_upload(client, measurement)
    with socket.create_connection(("127.0.0.1", GRANT_PORT), timeout=10) as connection:
        connection.sendall(url.encode("ascii") + b"\n")
        with connection.makefile("rb") as reply:
            if reply.readline(10) != b"accepted\n":
                raise BackupError("The SSM receiver did not accept the upload grant.")
    print("The PROD node received the one-object upload grant.")


def verify_s3(client, measurement):
    protected = bucket_settings(client)
    scope = {"Bucket": BUCKET, "Key": object_key(measurement["archive"]), "ExpectedBucketOwner": ACCOUNT}
    head = client.head_object(**scope, ChecksumMode="ENABLED")
    expected = upload_headers(measurement)["x-amz-checksum-sha256"]
    if (head["ContentLength"] != measurement["bytes"] or head.get("ChecksumSHA256") != expected
            or head.get("ServerSideEncryption") != "AES256" or not head.get("VersionId")):
        raise BackupError("Stored S3 object length, checksum, encryption or version did not match the receipt.")
    result = client.get_object(**scope, VersionId=head["VersionId"])
    with closing(result["Body"]) as body:
        size = 0
        checksum = hashlib.sha256()
        for chunk in body.iter_chunks(chunk_size=1024 * 1024):
            size += len(chunk)
            checksum.update(chunk)
    if size != measurement["bytes"] or checksum.hexdigest() != measurement["sha256"]:
        raise BackupError("Independent S3 readback did not match the sealed archive.")
    return {"bucket": BUCKET, "key": scope["Key"], "version_id": head["VersionId"], "bytes": size,
            "sha256": checksum.hexdigest(), "bucket_controls": protected, "verified_utc": datetime.now(timezone.utc).isoformat()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("collect")
    commands.add_parser("scheduled")
    idle = commands.add_parser("exporter-idle")
    idle.add_argument("seconds", type=int, choices=(420, 600, 900), help="Required dispatch-free interval")
    sender = commands.add_parser("upload")
    sender.add_argument("archive")
    for command in ("send-grant", "verify"):
        commands.add_parser(command).add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "collect":
            collect()
        elif args.command == "scheduled":
            collect(publish_scheduled)
        elif args.command == "exporter-idle":
            require_prod_host()
            exporter_guard(args.seconds)
        elif args.command == "upload":
            upload(args.archive)
        elif args.command == "send-grant":
            send_grant(s3_client(), receipt(args.receipt))
        else:
            print(json.dumps(verify_s3(s3_client(), receipt(args.receipt))))
    except (BackupError, OSError, ValueError, LookupError, StopIteration, sqlite3.Error, http.client.HTTPException) as error:
        # Errors from network or tool structures can contain signed URLs or raw output.
        message = str(error) if isinstance(error, BackupError) else type(error).__name__
        print(f"Backup failed: {message}", file=sys.stderr)
        return 1
    except Exception as error:
        # The workstation AWS client may include request material in its exception text.
        code = getattr(error, "response", {}).get("Error", {}).get("Code")
        detail = code if code and re.fullmatch(r"[A-Za-z0-9]+", code) else type(error).__name__
        print(f"Backup failed: {detail}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
