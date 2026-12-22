from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tarfile
import time
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.response import StreamingBody
import pytest


spec = importlib.util.spec_from_file_location("prod_backup", Path(__file__).with_name("prod-backup.py"))
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)
ARCHIVE = "libraflow-prod-20261211T060000Z-00112233.tar"


def test_online_snapshot_and_manifest(tmp_path):
    source = tmp_path / "source.sqlite3"
    stage = tmp_path / "stage"
    stage.mkdir()
    output = stage / "snapshot.sqlite3"
    with sqlite3.connect(source) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.executescript("""
            CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
            INSERT INTO settings VALUES ('first_date','2026-12-08'),('next_date','2026-12-11');
            CREATE TABLE runs (day TEXT, complete INTEGER, payload BLOB);
            INSERT INTO runs VALUES ('2026-12-10',1,X'0102');
        """)
        writer.execute("INSERT INTO runs VALUES ('2026-12-11',0,X'0304')")
        assert backup.sqlite_snapshot(source, output) == {
            "first_date": "2026-12-08", "next_date": "2026-12-11", "pending_runs": 0,
        }
        with sqlite3.connect(output) as snapshot:
            assert snapshot.execute("SELECT payload FROM runs").fetchall() == [(b"\x01\x02",)]
        writer.rollback()
    target = tmp_path / ARCHIVE
    summary = backup.archive_backup(stage, target)
    assert summary["sha256"] == sha256(target.read_bytes()).hexdigest()
    with tarfile.open(target, "r") as archive:
        assert set(archive.getnames()) == {"manifest.json", output.name}
        manifest = json.load(archive.extractfile("manifest.json"))
        data = archive.extractfile(output.name).read()
    assert manifest["artifacts"] == [{"name": output.name, "bytes": len(data), "sha256": sha256(data).hexdigest()}]


def test_s3_signature_and_readback():
    s3 = boto3.client("s3", region_name=backup.REGION, aws_access_key_id="local-fixture", aws_secret_access_key="local-fixture",
                      config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    content = b"S3 readback fixture"
    receipt = {"archive": ARCHIVE, "bytes": len(content), "sha256": sha256(content).hexdigest()}
    url = urlsplit(backup.sign_upload(s3, receipt))
    assert (url.scheme, url.hostname, url.path) == ("https", f"{backup.BUCKET}.s3.{backup.REGION}.amazonaws.com",
                                                    f"/prod/libraflow/{ARCHIVE}")
    options = parse_qs(url.query)
    assert options["X-Amz-Expires"] == ["600"]
    assert set(options["X-Amz-SignedHeaders"][0].split(";")) == {
        "host", "content-length", "content-type", "if-none-match", "x-amz-checksum-sha256",
        "x-amz-expected-bucket-owner", "x-amz-server-side-encryption",
    }
    headers = backup.upload_headers(receipt)
    assert headers["If-None-Match"] == "*"
    client = Mock()
    client.head_bucket.return_value = {"ResponseMetadata": {"HTTPHeaders": {"x-amz-bucket-region": backup.REGION}}}
    public = dict.fromkeys(("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets"), True)
    client.get_public_access_block.return_value = {"PublicAccessBlockConfiguration": public}
    client.get_bucket_ownership_controls.return_value = {"OwnershipControls": {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}}
    client.get_bucket_encryption.return_value = {"ServerSideEncryptionConfiguration": {"Rules": [
        {"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}},
    ]}}
    client.get_bucket_versioning.return_value = {"Status": "Enabled"}
    bucket_arn = f"arn:aws:s3:::{backup.BUCKET}"
    client.get_bucket_policy.return_value = {"Policy": json.dumps({"Statement": [
        {"Sid": "RequireTLS", "Effect": "Deny", "Principal": "*", "Action": "s3:*",
         "Resource": [bucket_arn, bucket_arn + "/*"], "Condition": {"Bool": {"aws:SecureTransport": "false"}}},
    ]})}
    client.head_object.return_value = {"ContentLength": len(content), "ServerSideEncryption": "AES256", "VersionId": "fixture",
                                       "ChecksumSHA256": headers["x-amz-checksum-sha256"]}
    client.get_object.return_value = {"Body": StreamingBody(io.BytesIO(content), len(content))}
    assert backup.verify_s3(client, receipt)["sha256"] == receipt["sha256"]
    client.get_object.return_value = {"Body": StreamingBody(io.BytesIO(b"x" * len(content)), len(content))}
    with pytest.raises(backup.BackupError, match="readback"):
        backup.verify_s3(client, receipt)
    public["RestrictPublicBuckets"] = False
    with pytest.raises(backup.BackupError, match="public access blocked"):
        backup.verify_s3(client, receipt)


@pytest.mark.parametrize("fail_step", [None, "put", "readback", "exporter"])
def test_scheduled_backup_verifies_exact_version_and_vetoes_failures(monkeypatch, tmp_path, fail_step):
    archive = tmp_path / ARCHIVE
    archive.write_bytes(b"synthetic archive")
    measurement = {"archive": archive.name, **backup.digest(archive)}
    checksum = backup.upload_headers(measurement)["x-amz-checksum-sha256"]
    calls = []

    def s3(_label, args):
        calls.append(args[2])
        assert args[args.index("--key") + 1] == backup.object_key(archive.name)
        if args[2] == "put-object":
            assert args[args.index("--if-none-match") + 1] == "*"
            assert args[args.index("--checksum-sha256") + 1] == checksum
            return json.dumps({"VersionId": "null" if fail_step == "put" else "sealed-version", "ChecksumSHA256": checksum})
        assert "--version-id" not in args
        assert args[args.index("--checksum-mode") + 1] == "ENABLED"
        Path(args[-1]).write_bytes(b"corrupted payload" if fail_step == "readback" else archive.read_bytes())
        return json.dumps({"VersionId": "sealed-version", "ChecksumSHA256": checksum,
                           "ServerSideEncryption": "AES256", "ContentLength": measurement["bytes"]})

    def guard(seconds):
        assert seconds == 60
        if fail_step == "exporter":
            raise backup.BackupError("Exporter is active.")

    monkeypatch.setattr(backup, "run", s3)
    monkeypatch.setattr(backup, "exporter_guard", guard)
    if fail_step is None:
        verified = backup.publish_scheduled(archive, measurement)
        assert verified["version_id"] == "sealed-version"
        assert verified["sha256"] == measurement["sha256"]
    else:
        with pytest.raises(backup.BackupError):
            backup.publish_scheduled(archive, measurement)
    assert calls == (["put-object"] if fail_step == "put" else ["put-object", "get-object"])


@pytest.mark.parametrize("failure, diagnostic, calls", [
    (None, "", ["put-object", "get-object"]),
    ("generation", "PostgreSQL dump failed.", []),
    ("upload", "Upload scheduled backup failed.", ["put-object"]),
    ("missing checksum", "S3 did not return the uploaded backup version and checksum.", ["put-object"]),
    ("wrong checksum", "Stored backup version, encryption, size or SHA-256 failed verification.", ["put-object", "get-object"]),
    ("wrong version", "Stored backup version, encryption, size or SHA-256 failed verification.", ["put-object", "get-object"]),
])
def test_scheduled_command_reports_outcome(monkeypatch, tmp_path, capsys, failure, diagnostic, calls):
    archive = tmp_path / ARCHIVE
    archive.write_bytes(b"synthetic archive")
    measurement = {"archive": archive.name, **backup.digest(archive)}
    checksum = backup.upload_headers(measurement)["x-amz-checksum-sha256"]
    observed = []

    def collect(publish):
        if failure == "generation":
            raise backup.BackupError(diagnostic)
        print(json.dumps(publish(archive, measurement)))

    def aws(label, args):
        action = args[2]
        observed.append(action)
        if action == "put-object":
            if failure == "upload":
                raise backup.BackupError(f"{label} failed.")
            response = {"VersionId": "written-version"}
            if failure != "missing checksum":
                response["ChecksumSHA256"] = checksum
            return json.dumps(response)
        Path(args[-1]).write_bytes(archive.read_bytes())
        return json.dumps({
            "VersionId": "different-version" if failure == "wrong version" else "written-version",
            "ChecksumSHA256": "incorrect" if failure == "wrong checksum" else checksum,
            "ServerSideEncryption": "AES256",
            "ContentLength": measurement["bytes"],
        })

    monkeypatch.setattr(sys, "argv", ["prod-backup.py", "scheduled"])
    monkeypatch.setattr(backup, "collect", collect)
    monkeypatch.setattr(backup, "run", aws)
    monkeypatch.setattr(backup, "exporter_guard", Mock())

    assert backup.main() == (1 if failure else 0)
    output = capsys.readouterr()
    assert observed == calls
    if failure:
        assert output.err.strip() == f"Backup failed: {diagnostic}"
        assert not output.out
    else:
        receipt = json.loads(output.out)
        assert receipt["version_id"] == "written-version"
        assert receipt["sha256"] == measurement["sha256"]
        assert not output.err


def test_one_shot_grant_receiver_stays_on_loopback(monkeypatch, capsys):
    with socket.socket() as port_picker:
        port_picker.bind(("127.0.0.1", 0))
        port = port_picker.getsockname()[1]
    monkeypatch.setattr(backup, "GRANT_PORT", port)
    with ThreadPoolExecutor(max_workers=1) as worker:
        result = worker.submit(backup.receive_grant)
        deadline = time.monotonic() + 5
        while True:
            try:
                connection = socket.create_connection(("127.0.0.1", port), timeout=1)
                break
            except ConnectionRefusedError:
                assert time.monotonic() < deadline
                time.sleep(0.01)
        with connection, connection.makefile("rb") as reply:
            connection.sendall(b"fixture secret upload grant\n")
            assert reply.readline() == b"accepted\n"
        assert result.result(timeout=1) == "fixture secret upload grant"
    assert "fixture secret" not in capsys.readouterr().out


def invoke(command, *, payload=None, env=None, timeout=50):
    result = subprocess.run(command, capture_output=True, input=payload, env=env, timeout=timeout)
    assert result.returncode == 0, f"{command[0]} fixture action exited {result.returncode}: {result.stderr.decode(errors='replace')[:500]}"
    return result.stdout


@pytest.fixture
def local_database(monkeypatch):
    if os.environ.get("LIBRAFLOW_BACKUP_DOCKER_TEST") != "1":
        pytest.skip("Enable the isolated local Docker tests explicitly.")
    docker = ["docker", "--context", "desktop-linux"]
    containers = {}

    def start(service, image, *, settings=None, readiness):
        name = f"libraflow-660728-{service}-{uuid4().hex[:8]}"
        flags = [item for key in settings or {} for item in ("--env", key)]
        invoke([*docker, "run", "-d", "--pull", "never", "--name", name, "--hostname", "lf-" + name[-8:],
                "--label", "libraflow.task=660728-test",
                *flags, image], env={**os.environ, **(settings or {})})
        containers[service] = name
        until = time.monotonic() + 75
        while True:
            probe = subprocess.run([*docker, "exec", name, *readiness], capture_output=True, timeout=20)
            if probe.returncode == 0:
                return [*docker, "exec", name]
            state = invoke([*docker, "inspect", "--format", "{{.State.Status}}", name]).strip()
            assert state == b"running", f"{service} fixture stopped during initialization ({state.decode()})"
            assert time.monotonic() < until, f"{service} fixture failed readiness"
            time.sleep(1)

    def command(service, *args, input_archive=False):
        flags = ["-i"] if input_archive else []
        return [*docker, "exec", *flags, containers[service], "timeout", "80", *args]

    monkeypatch.setattr(backup, "db_command", command)
    yield start, command
    for name in containers.values():
        subprocess.run([*docker, "rm", "--force", "--volumes", name], check=True, capture_output=True, timeout=15)


def test_real_postgres_custom_dumps(local_database, tmp_path):
    start, command = local_database
    start("postgres", "postgres:17-alpine", settings={"POSTGRES_PASSWORD": uuid4().hex},
          readiness=("pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres"))
    sql = b"""CREATE ROLE libra_users LOGIN;
CREATE ROLE libra_loans LOGIN;
CREATE ROLE libra_loan_export LOGIN;
CREATE DATABASE users_db OWNER libra_users;
CREATE DATABASE loans_db OWNER libra_loans;
\\connect users_db
CREATE TABLE fixture AS SELECT 'user data'::text AS value;
\\connect loans_db
CREATE TABLE fixture AS SELECT 'loan data'::text AS value;
"""
    invoke(command("postgres", "psql", "-X", "-v", "ON_ERROR_STOP=1", "-U", "postgres", input_archive=True), payload=sql)
    backup.postgres(tmp_path)
    assert (tmp_path / "postgres-users_db.dump").read_bytes().startswith(b"PGDMP")
    assert (tmp_path / "postgres-loans_db.dump").read_bytes().startswith(b"PGDMP")
    assert "CREATE ROLE libra_loan_export;" in (tmp_path / "postgres-roles.sql").read_text()


def test_real_mongo_archives(local_database, tmp_path):
    start, command = local_database
    execute = start("mongodb", "mongo:8.0", settings={"MONGO_INITDB_ROOT_USERNAME": "admin",
                    "MONGO_INITDB_ROOT_PASSWORD": uuid4().hex}, readiness=("sh", "-c", "test \"$(cat /proc/1/comm)\" = mongod && mongosh --quiet --eval 'db.adminCommand({ping:1}).ok'"))
    script = ('const c=new Mongo("127.0.0.1:27017"); c.getDB("admin").auth(process.env.MONGO_INITDB_ROOT_USERNAME, '
              'process.env.MONGO_INITDB_ROOT_PASSWORD); for (const n of ["books_db","notifications_db"]) '
              'c.getDB(n).fixture.insertOne({title:"local backup fixture"});')
    invoke([*execute, "mongosh", "--nodb", "--quiet", "--eval", script])
    backup.mongo(tmp_path)
    for name in ("books_db", "notifications_db"):
        validator = backup.MONGO_DUMP.split("GOMAXPROCS=1")[0] + (
            'GOMAXPROCS=1 mongorestore --config "$config" --host 127.0.0.1 '
            '--username "$MONGO_INITDB_ROOT_USERNAME" --authenticationDatabase admin --archive --gzip --dryRun\n'
        )
        payload = (tmp_path / f"mongo-{name}.archive.gz").read_bytes()
        invoke(command("mongodb", "sh", "-c", validator, input_archive=True), payload=payload)


def test_real_rabbitmq_definitions_exclude_user_hashes(local_database, tmp_path):
    start, command = local_database
    start("rabbitmq", "rabbitmq:4.2-alpine", settings={"RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS": "+S 2:2 +A 2",
          "RABBITMQ_CTL_ERL_ARGS": "+S 1:1 +A 1"}, readiness=("sh", "-c", "netstat -ln | grep -q ':5672 '"))
    fixture = {"queues": [{"name": "notification.fixture", "vhost": "/", "durable": True, "auto_delete": False, "arguments": {}}]}
    invoke(command("rabbitmq", "sh", "-c", "cat >/tmp/fixture.json && rabbitmqctl --quiet import_definitions /tmp/fixture.json",
                   input_archive=True), payload=json.dumps(fixture).encode())
    backup.rabbitmq(tmp_path)
    data = (tmp_path / "rabbitmq-definitions.json").read_text()
    assert "notification.fixture" in data and '"durable": true' in data
    assert "password_hash" not in data and '"users"' not in data
