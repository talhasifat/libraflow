import base64
import importlib.util
import json
import os
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from botocore.exceptions import ClientError
from sqlalchemy import create_engine

from loan_export.__main__ import catch_up, run_date
from loan_export.checkpoint import open_checkpoint
from loan_export.destinations import Databricks, RawBucket
from loan_export.source import Export, ExportError, Manifest, document, extract, window


FIRST = date(2026, 12, 4)
BUCKET = "fixture-bucket"
VOLUME = "/Volumes/workspace/default/fixture"
ACCOUNT = "012345678901"


def file_for(day, payload=b'{"loan_id":"fixture"}\n'):
    start, end = window(day)
    return Export(Manifest(day.isoformat(), start.isoformat(), end.isoformat(), payload.count(b"\n"),
                           1, 0, len(payload), sha256(payload).hexdigest()), payload)


class MemoryS3:
    def __init__(self, events):
        self.files = {}
        self.events = events

    def put_object(self, **args):
        assert args["Bucket"] == BUCKET and args["ExpectedBucketOwner"] == ACCOUNT
        assert args["IfNoneMatch"] == "*" and args["ServerSideEncryption"] == "AES256"
        body = args["Body"]
        assert args["ChecksumSHA256"] == base64.b64encode(sha256(body).digest()).decode()
        if args["Key"] in self.files:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.files[args["Key"]] = body
        self.events.append(("s3_put", args["Key"]))

    def head_object(self, **args):
        assert args["ChecksumMode"] == "ENABLED"
        body = self.files[args["Key"]]
        self.events.append(("s3_verified", args["Key"]))
        return {"ContentLength": len(body), "ChecksumSHA256": base64.b64encode(sha256(body).digest()).decode()}


class DatabricksAPI:
    def __init__(self, events):
        self.events = events
        self.files = {}
        self.runs = {}
        self.fail_upload = False
        self.lose_submit_response = False
        self.job_result = "SUCCESS"
        self.wrong_result = False
        self.repaired = False

    def handle(self, request):
        path = request.url.path
        if path.startswith("/api/2.0/fs/directories"):
            assert request.method == "PUT"
            return httpx.Response(200)
        if path.startswith("/api/2.0/fs/files"):
            if request.method == "PUT":
                assert request.url.params["overwrite"] == "false"
                if self.fail_upload:
                    return httpx.Response(503)
                if path in self.files:
                    return httpx.Response(409)
                self.files[path] = request.content
                self.events.append(("databricks_put", path))
                return httpx.Response(204)
            assert request.method == "GET"
            self.events.append(("databricks_download", path))
            return httpx.Response(200, content=self.files[path])
        if path.endswith("/run-now"):
            body = json.loads(request.content)
            token = body["idempotency_token"]
            assert len(token) == 64 and body["job_id"] == 42
            if token not in self.runs:
                self.runs[token] = (len(self.runs) + 1, body["job_parameters"])
                self.events.append(("submitted", body["job_parameters"]["export_date"]))
            if self.lose_submit_response:
                return httpx.Response(503)
            return httpx.Response(200, json={"run_id": self.runs[token][0]})
        run_id = int(request.url.params["run_id"])
        if path.endswith("/runs/get"):
            attempts = [{"task_key": "validate_loan_export", "run_id": run_id + 100,
                         "attempt_number": int(self.repaired), "state": {"result_state": self.job_result}}]
            if self.repaired:
                attempts.insert(0, {"task_key": "validate_loan_export", "run_id": run_id + 200,
                                    "attempt_number": 0, "state": {"result_state": "FAILED"}})
            return httpx.Response(200, json={
                "state": {"life_cycle_state": "TERMINATED", "result_state": self.job_result},
                "tasks": attempts,
            })
        assert path.endswith("/get-output")
        proof = next(params for parent_id, params in self.runs.values() if parent_id + 100 == run_id)
        result = {"date": proof["export_date"], "sha256": proof["sha256"], "records": int(proof["expected_rows"]),
                  "borrows": int(proof["borrows"]), "returns": int(proof["returns"])}
        if self.wrong_result:
            result["date"] = "2026-12-01"
        return httpx.Response(200, json={"notebook_output": {"result": json.dumps(result)}})


@pytest.fixture
def services():
    events = []
    s3 = MemoryS3(events)
    api = DatabricksAPI(events)
    with httpx.Client(base_url="https://fixture.example", transport=httpx.MockTransport(api.handle)) as client:
        yield RawBucket(s3, BUCKET, ACCOUNT), Databricks(client, VOLUME, 42, "validate_loan_export"), s3, api, events


def test_success_and_safe_repeat(tmp_path, services):
    raw, dbx, s3, api, events = services
    expected = file_for(FIRST)
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        run_date(state, file_for, raw, dbx, FIRST, 0)
        before = events.copy()
        run_date(state, lambda _: pytest.fail("already completed"), raw, dbx, FIRST, 0)
        assert state.next_date == FIRST + timedelta(days=1)
        assert state.get(FIRST).run_id == 1 and state.get(FIRST).complete
        assert before == events
        assert dbx.verify(expected) == raw.verify(expected) == expected.manifest.sha256
    path = document(FIRST)
    assert s3.files[path] == api.files[f"/api/2.0/fs/files{VOLUME}/{path}"] == expected.payload
    assert [entry[0] for entry in before] == ["s3_put", "s3_verified", "databricks_put", "databricks_download", "submitted"]


def test_partial_upload_recovers_original_bytes_after_restart(tmp_path, services):
    raw, dbx, s3, api, events = services
    api.fail_upload = True
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        with pytest.raises(ExportError, match="HTTP 503"):
            run_date(state, file_for, raw, dbx, FIRST, 0)
        assert state.next_date == FIRST and state.get(FIRST).run_id is None
    assert len(s3.files) == 1 and not api.runs

    api.fail_upload = False
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        run_date(state, lambda _: pytest.fail("should reuse exact bytes"), raw, dbx, FIRST, 0)
        assert state.get(FIRST).complete
    assert list(api.files.values()) == list(s3.files.values()) == [file_for(FIRST).payload]
    assert sum(event[0] == "s3_put" for event in events) == 1


def test_lost_job_submission_response_reuses_idempotency_token(tmp_path, services):
    raw, dbx, _, api, _ = services
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        api.lose_submit_response = True
        with pytest.raises(ExportError, match="HTTP 503"):
            run_date(state, file_for, raw, dbx, FIRST, 0)
        assert state.next_date == FIRST and not state.get(FIRST).run_id
        api.lose_submit_response = False
        run_date(state, file_for, raw, dbx, FIRST, 0)
        assert state.get(FIRST).run_id == 1
    assert len(api.runs) == 1


@pytest.mark.parametrize("failed_job", [True, False])
def test_failed_or_wrong_processing_cannot_advance_checkpoint(tmp_path, services, failed_job):
    raw, dbx, _, api, _ = services
    api.job_result = "FAILED" if failed_job else "SUCCESS"
    api.wrong_result = not failed_job
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        with pytest.raises(ExportError, match="failed|different data"):
            run_date(state, file_for, raw, dbx, FIRST, 0)
        assert state.next_date == FIRST and state.get(FIRST).run_id == 1
        assert not state.get(FIRST).complete
        api.job_result = "SUCCESS"
        api.wrong_result = False
        api.repaired = failed_job
        run_date(state, file_for, raw, dbx, FIRST, 0)
        assert state.get(FIRST).complete
    assert len(api.runs) == 1


def test_catch_up_is_bounded_and_chronological(tmp_path, services):
    raw, dbx, _, _, events = services
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        with pytest.raises(ExportError, match="checkpoint sequence"):
            run_date(state, file_for, raw, dbx, FIRST + timedelta(days=2), 0)
        catch_up(state, file_for, raw, dbx, FIRST + timedelta(days=2), max_days=2, timeout=0)
        assert state.next_date == FIRST + timedelta(days=2)
        catch_up(state, file_for, raw, dbx, FIRST + timedelta(days=2), max_days=2, timeout=0)
        assert state.next_date == FIRST + timedelta(days=3)
    assert [day for event, day in events if event == "submitted"] == ["2026-12-04", "2026-12-05", "2026-12-06"]


def test_catch_up_stops_at_failed_date(tmp_path, services):
    raw, dbx, _, _, events = services
    dates = []

    def source(day):
        dates.append(day)
        if day > FIRST:
            raise ExportError("interrupted extraction")
        return file_for(day)

    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        with pytest.raises(ExportError, match="interrupted extraction"):
            catch_up(state, source, raw, dbx, FIRST + timedelta(days=2), max_days=4, timeout=0)
        assert state.next_date == FIRST + timedelta(days=1)
    assert dates == [FIRST, FIRST + timedelta(days=1)]
    assert [day for event, day in events if event == "submitted"] == [FIRST.isoformat()]


def test_overlapping_runner_and_unsubmitted_checkpoint_are_rejected(tmp_path):
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        with pytest.raises(ExportError, match="Another exporter"):
            with open_checkpoint(tmp_path, FIRST, "fixture"):
                pytest.fail("second lock acquired")
        with pytest.raises(ExportError, match="no submitted run"):
            state.finish(FIRST)
        assert state.next_date == FIRST


@pytest.mark.parametrize("destination", ["s3", "databricks"])
def test_existing_conflicting_bytes_are_never_replaced(tmp_path, services, destination):
    raw, dbx, s3, api, _ = services
    original = b"different bytes"
    key = document(FIRST)
    target = s3.files if destination == "s3" else api.files
    key = key if destination == "s3" else f"/api/2.0/fs/files{VOLUME}/{key}"
    target[key] = original
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        with pytest.raises(ExportError, match="differs|different file"):
            run_date(state, file_for, raw, dbx, FIRST, 0)
        assert state.next_date == FIRST and target[key] == original and not api.runs


def test_extract_error_leaves_no_checkpoint_or_upload(tmp_path, services):
    raw, dbx, s3, api, _ = services
    def broken_source(_):
        raise ExportError("PostgreSQL error")
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        with pytest.raises(ExportError, match="PostgreSQL error"):
            run_date(state, broken_source, raw, dbx, FIRST, 0)
        assert state.next_date == FIRST and state.get(FIRST) is None
    assert not s3.files and not api.files and not api.runs


def test_empty_date_is_uploaded_and_processed(tmp_path, services):
    raw, dbx, s3, api, _ = services
    with open_checkpoint(tmp_path, FIRST, "fixture") as state:
        run_date(state, lambda day: file_for(day, b""), raw, dbx, FIRST, 0)
        assert state.get(FIRST).complete
    assert list(s3.files.values()) == list(api.files.values()) == [b""]


@pytest.fixture(scope="module")
def postgres():
    dsn = os.environ.get("LOAN_EXPORT_TEST_DSN")
    if not dsn:
        pytest.skip("Set LOAN_EXPORT_TEST_DSN for the isolated PostgreSQL test.")
    target = psycopg.conninfo.conninfo_to_dict(dsn)
    assert target.get("host") == "127.0.0.1" and target.get("dbname") == "loans_fixture"
    path = (Path(__file__).resolve().parents[2] / "loan-service/migrations/versions/20260101_initial.py")
    spec = importlib.util.spec_from_file_location("libraflow_fixture_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine(dsn.replace("postgresql://", "postgresql+psycopg://", 1))
    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
    try:
        yield dsn
    finally:
        engine.dispose()


def test_actual_postgres_boundaries_stable_identity_and_business_counts(postgres):
    lo, hi = window(FIRST)
    assert lo == datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)
    assert hi == datetime(2026, 12, 4, 18, 0, tzinfo=timezone.utc)
    inside = hi - timedelta(microseconds=1)
    outside = lo - timedelta(microseconds=1)
    ids = [UUID(int=idx) for idx in range(1, 7)]
    with psycopg.connect(postgres) as db:
        for idx, (updated, borrowed, returned) in enumerate([
            (outside, None, None), (lo, lo, None), (inside, outside, inside),
            (hi, hi, None), (hi + timedelta(hours=1), inside, hi), (lo, None, None),
        ]):
            db.execute("""INSERT INTO loans (id,user_id,book_id,book_title,status,borrowed_at,returned_at,
                          idempotency_key,correlation_id,created_at,updated_at)
                          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                       (ids[idx], uuid4(), str(idx), "পরীক্ষা", "RETURNED", borrowed, returned,
                        str(idx), uuid4(), outside, updated))
    result = extract(postgres, FIRST)
    rows = [json.loads(line) for line in result.payload.splitlines()]
    assert [row["loan_id"] for row in rows] == [str(ids[1]), str(ids[5]), str(ids[2])]
    assert all("user_id" not in row and "idempotency_key" not in row for row in rows)
    assert (result.manifest.records, result.manifest.borrows, result.manifest.returns) == (3, 2, 1)
    assert extract(postgres, FIRST) == result
    assert extract(postgres, FIRST + timedelta(days=1)).manifest.records == 2
    empty = extract(postgres, FIRST + timedelta(days=2))
    assert empty.payload == b"" and empty.manifest.sha256 == sha256(b"").hexdigest()
    assert (empty.manifest.records, empty.manifest.borrows, empty.manifest.returns) == (0, 0, 0)


def test_open_date_cannot_be_extracted():
    with pytest.raises(ExportError, match="Only closed"):
        extract("unused", date(2099, 1, 1))
