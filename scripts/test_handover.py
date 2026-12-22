"""Offline handover tests. No workspaces, AWS, subprocesses or Docker required."""
from hashlib import sha256
from io import BytesIO
import gzip
import json
import sqlite3
import tarfile
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "infra/databricks"))
sys.path.insert(0, str(ROOT / "scripts"))
import handover
import isolated_restore


class Handover(unittest.TestCase):
    def setUp(self):
        self.schema = "recovery_test01"
        self.row = dict(export_date="2020-01-02", version="v1", bytes=0, expected_rows=0,
                        borrows=0, returns=0, sha256=sha256(b"").hexdigest(),
                        key="loans/date=2020-01-02/loans-daily.jsonl")
        self.s3 = Mock()
        self.files = Mock()
        self.s3.get_object.return_value = {"Body": BytesIO(), "VersionId": "v1"}
        self.files.download.return_value.contents = BytesIO()

    def stage(self):
        return handover.stage([self.row], self.schema, self.s3, self.files, "example", "123456789012")

    def test_job_and_notebooks(self):
        job, source = handover.plan("/Shared/test", "ops@example.invalid", self.schema)
        self.assertEqual(len(job["tasks"]), 3)
        self.assertIn({"name": "verify_complete_date", "default": "true"}, job["parameters"])
        for text in source.values():
            self.assertIn(self.schema, text)
            self.assertNotIn("workspace.default", text)
            self.assertNotIn("workspace/default", text)
        live, notebooks = handover.plan("/Shared/test", "ops@example.invalid", dashboard="a" * 32)
        self.assertEqual(len(live["tasks"]), 4)
        self.assertNotIn("job_id", live)
        self.assertNotIn("{{", json.dumps(live))
        for name, filename in handover.FILES.items():
            self.assertEqual(notebooks[name], (handover.HERE / filename).read_text(encoding="utf-8"))
        self.assertTrue(json.loads((handover.HERE / "libraflow-daily-business-report.lvdash.json").read_text())["pages"])

    def test_stage_is_versioned_and_no_overwrite(self):
        params = self.stage()[0]["job_parameters"]
        self.assertEqual(self.s3.get_object.call_args.kwargs["VersionId"], "v1")
        self.assertFalse(self.files.upload.call_args.kwargs["overwrite"])
        self.assertEqual(params["export_path"], "/Volumes/workspace/recovery_test01/raw/" + self.row["key"])

    def test_isolation_and_manifest(self):
        for unsafe in ("default", "../recovery_escape", "recovery_../../default", ""):
            with self.assertRaises(ValueError):
                handover.recovery_path(unsafe)
        with self.assertRaises(ValueError):
            handover.validate_manifest([self.row, self.row])
        for key, value in (("version", "null"), ("key", "another_object"), ("bytes", -1)):
            with self.assertRaises(ValueError):
                handover.validate_manifest([{**self.row, key: value}])

    def test_reject_damaged_input(self):
        self.row["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "input"):
            self.stage()
        self.files.upload.assert_not_called()

    def test_reject_damaged_transfer(self):
        self.files.download.return_value.contents = BytesIO(b"wrong")
        with self.assertRaisesRegex(ValueError, "readback"):
            self.stage()

    @patch.object(isolated_restore, "docker")
    def test_sealed_archive_without_restoring(self, docker):
        now = "2020-01-02T12:00:00Z"
        parts = {name: b"fixture" for name in isolated_restore.ARTIFACTS}
        for name in parts:
            if name.endswith(".gz"):
                parts[name] = gzip.compress(bytes.fromhex("6de29981"))
        parts["recovery.json"] = json.dumps({"captured_utc": now, "helm": {"revision": 1}}).encode()
        parts["postgres-roles.sql"] = b"CREATE ROLE libra_users; CREATE ROLE libra_loans; CREATE ROLE libra_loan_export;"
        db = sqlite3.connect(":memory:")
        try:
            db.executescript("""
                CREATE TABLE settings(key, value);
                INSERT INTO settings VALUES ('first_date','2020-01-01'), ('next_date','2020-01-02');
                CREATE TABLE runs(complete);
            """)
            parts["exporter-checkpoint.sqlite3"] = db.serialize()
        finally:
            db.close()
        manifest = [{"name": k, "bytes": len(v), "sha256": sha256(v).hexdigest()} for k, v in parts.items()]
        parts["manifest.json"] = json.dumps({"format": 1, "created_utc": now, "artifacts": manifest}).encode()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sealed"
            for damaged in (False, True):
                if damaged:
                    parts["postgres-users_db.dump"] = b"damaged"
                with tarfile.open(path, "w") as archive:
                    for name, content in parts.items():
                        info = tarfile.TarInfo(name)
                        info.size = len(content)
                        archive.addfile(info, BytesIO(content))
                digest = sha256(path.read_bytes()).hexdigest()
                if damaged:
                    with self.assertRaises(AssertionError):
                        isolated_restore.verify(path, digest)
                else:
                    _, result, _ = isolated_restore.verify(path, digest)
                    self.assertEqual(result["exporter_checkpoint"]["pending_runs"], 0)
        docker.assert_not_called()

    @patch.object(isolated_restore, "docker")
    def test_bad_archive_fails_before_docker(self, docker):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture"
            path.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                isolated_restore.verify(path, "0" * 64)
        docker.assert_not_called()

    @patch.object(isolated_restore, "docker", return_value=b'[{"Endpoints":{"docker":{"Host":"tcp://remote"}}}]')
    def test_no_remote_restore(self, docker):
        with self.assertRaisesRegex(ValueError, "remote"):
            isolated_restore.restore({}, {}, None, None)
        self.assertEqual(docker.call_count, 1)


if __name__ == "__main__":
    unittest.main()
