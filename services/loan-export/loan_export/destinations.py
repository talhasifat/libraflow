import base64
import json
import time
from hashlib import sha256
from urllib.parse import quote, urlsplit

import httpx
from botocore.exceptions import ClientError

from .source import ExportError, document


class RawBucket:
    def __init__(self, client, bucket, account):
        self.client = client
        self.bucket = bucket
        self.account = account

    def publish(self, export):
        data = export.manifest
        checksum = base64.b64encode(bytes.fromhex(data.sha256)).decode("ascii")
        try:
            self.client.put_object(
                Bucket=self.bucket, Key=document(data.date), Body=export.payload, IfNoneMatch="*",
                ChecksumSHA256=checksum, ContentType="application/x-ndjson", ServerSideEncryption="AES256",
                ExpectedBucketOwner=self.account,
            )
        except ClientError as error:
            if error.response["Error"]["Code"] not in {"PreconditionFailed", "412"}:
                raise
        self.verify(export)

    def verify(self, export):
        data = export.manifest
        checksum = base64.b64encode(bytes.fromhex(data.sha256)).decode("ascii")
        stored = self.client.head_object(Bucket=self.bucket, Key=document(data.date), ChecksumMode="ENABLED",
                                         ExpectedBucketOwner=self.account)
        if stored.get("ChecksumSHA256") != checksum or stored["ContentLength"] != data.size:
            raise ExportError(f"S3 checksum or size differs for {data.date}. The existing file was preserved.")
        return data.sha256


class Databricks:
    def __init__(self, client, volume, job_id, task_key):
        self.client = client
        self.volume = volume
        self.job_id = job_id
        self.task_key = task_key

    def file_path(self, day):
        return f"{self.volume}/{document(day)}"

    def publish(self, export):
        data = export.manifest
        path = self.file_path(data.date)
        for directory in (f"{self.volume}/loans", path.rsplit("/", 1)[0]):
            self.request("PUT", f"/api/2.0/fs/directories{quote(directory, safe='/')}")
        self.request("PUT", f"/api/2.0/fs/files{quote(path, safe='/')}", allow_conflict=True,
                     params={"overwrite": "false"}, content=export.payload,
                     headers={"Content-Type": "application/octet-stream"})
        self.verify(export)

    def verify(self, export):
        data = export.manifest
        path = self.file_path(data.date)
        digest = sha256()
        size = 0
        lines = 0
        with self.client.stream("GET", f"/api/2.0/fs/files{quote(path, safe='/')}") as response:
            self.check(response)
            for chunk in response.iter_bytes(64 * 1024):
                size += len(chunk)
                if size > data.size:
                    raise ExportError(f"Databricks contains a different file for {data.date}.")
                digest.update(chunk)
                lines += chunk.count(b"\n")
        if digest.hexdigest() != data.sha256 or size != data.size or lines != data.records:
            raise ExportError(f"Databricks checksum, size or row count differs for {data.date}.")
        return data.sha256

    def submit(self, export):
        data = export.manifest
        path = self.file_path(data.date)
        result = self.request("POST", "/api/2.2/jobs/run-now", json={
            "job_id": self.job_id,
            "idempotency_token": sha256(f"libraflow-loan-export:{self.job_id}:{path}".encode()).hexdigest(),
            "job_parameters": {"export_path": path, "export_date": data.date, "sha256": data.sha256,
                               "expected_rows": str(data.records), "borrows": str(data.borrows), "returns": str(data.returns)},
        }).json()
        return int(result["run_id"])

    def wait(self, run_id, export, timeout):
        deadline = time.monotonic() + timeout
        while True:
            run = self.request("GET", "/api/2.2/jobs/runs/get", params={"run_id": run_id}).json()
            state = run.get("state", {})
            if state.get("life_cycle_state") in {"TERMINATED", "SKIPPED", "INTERNAL_ERROR"}:
                if state.get("result_state") != "SUCCESS":
                    raise ExportError(f"Databricks run {run_id} failed. Repair that run before retrying this date.")
                self.verify_result(run_id, run, export)
                return
            if time.monotonic() >= deadline:
                raise ExportError(f"Databricks run {run_id} is still pending. Rerun the exporter to resume polling.")
            time.sleep(min(10, max(0, deadline - time.monotonic())))

    def verify_result(self, run_id, run, export):
        task = max(
            (task for task in run.get("tasks", []) if task.get("task_key") == self.task_key),
            key=lambda task: ((task.get("state") or {}).get("result_state") == "SUCCESS",
                              task.get("attempt_number", 0), task.get("start_time", 0)),
            default=None,
        )
        if task is None:
            raise ExportError(f"Databricks run {run_id} is missing the configured validation task.")
        result = self.request("GET", "/api/2.2/jobs/runs/get-output", params={"run_id": task["run_id"]}).json()
        data = export.manifest
        try:
            proof = json.loads(result["notebook_output"]["result"])
        except (KeyError, TypeError, ValueError):
            raise ExportError(f"Databricks run {run_id} did not return the expected daily validation result.") from None
        if proof != {"date": data.date, "sha256": data.sha256, "records": data.records,
                     "borrows": data.borrows, "returns": data.returns}:
            raise ExportError(f"Databricks run {run_id} returned a result for different data.")

    @staticmethod
    def check(response):
        if not response.is_success:
            raise ExportError(f"Databricks {response.request.method} request failed (HTTP {response.status_code}).")

    def request(self, method, path, *, allow_conflict=False, **kwargs):
        response = self.client.request(method, path, **kwargs)
        if not (allow_conflict and response.status_code in {409, 412}):
            self.check(response)
        return response


def databricks_http(host, token):
    parsed = urlsplit(host)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.port not in {None, 443}
            or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
        raise ExportError("Use the approved Databricks HTTPS workspace origin.")
    return httpx.Client(base_url=host, headers={"Authorization": f"Bearer {token}"}, timeout=45, follow_redirects=False)
