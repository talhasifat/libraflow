"""Run the production notebooks' pre-Spark checks with in-memory Volume files."""
import hashlib
import io
import json
import runpy
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
DAY = "2026-12-14"
ROW = {
    "loan_id": "fixture", "book_id": "book", "book_title": "Test book", "status": "ACTIVE",
    "created_at": DAY + "T01:00:00Z", "borrowed_at": DAY + "T01:00:00Z",
    "updated_at": DAY + "T02:00:00Z", "due_at": "2027-01-01T00:00:00Z", "returned_at": None,
}


class NotebookExit(Exception):
    pass


def run_file(filename, rows, **overrides):
    payload = b"".join(json.dumps(r).encode() + b"\n" for r in rows)
    day = overrides.get("export_date", DAY)
    path = f"/Volumes/workspace/default/libraflow_checkpoint1/loans/date={day}/loans-daily.jsonl"
    params = {"export_date": day, "export_path": path, "sha256": hashlib.sha256(payload).hexdigest(),
              "expected_rows": str(len(rows)), "borrows": str(len(rows)), "returns": "0", **overrides}
    widgets = SimpleNamespace(get=params.__getitem__, text=Mock())
    values = Mock()
    def finish(result):
        raise NotebookExit(result)
    utils = SimpleNamespace(widgets=widgets, notebook=SimpleNamespace(exit=finish),
                            jobs=SimpleNamespace(taskValues=values))
    def open_fixture(name, mode):
        assert (name, mode) == (path, "rb")
        return io.BytesIO(payload)
    # All Bronze fixtures must be rejected before Spark is invoked.
    sql = ModuleType("pyspark.sql")
    sql.functions = ModuleType("pyspark.sql.functions")
    with patch.dict(sys.modules, {"pyspark": ModuleType("pyspark"), "pyspark.sql": sql}):
        try:
            runpy.run_path(str(ROOT / filename), init_globals={"dbutils": utils, "open": open_fixture})
        except NotebookExit as result:
            return json.loads(str(result)), values
    raise AssertionError("Notebook did not return its validation receipt")


class QualityGates(unittest.TestCase):
    def validate(self, rows, **params):
        return run_file("validate-daily-loan-export.py", rows, **params)

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "duplicate loan ID"):
            self.validate([ROW, ROW])

    def test_missing_required(self):
        with self.assertRaisesRegex(ValueError, "Missing field: book_title"):
            run_file("libraflow-bronze-silver.py", [dict(ROW, book_title=" ")])

    def test_unknown_status(self):
        with self.assertRaisesRegex(ValueError, "Invalid loan status"):
            run_file("libraflow-bronze-silver.py", [dict(ROW, status="UNKNOWN")])

    def test_invalid_type(self):
        with self.assertRaisesRegex(ValueError, "Invalid type: book_id"):
            run_file("libraflow-bronze-silver.py", [dict(ROW, book_id=42)])

    def test_privacy(self):
        with self.assertRaisesRegex(ValueError, "Unexpected schema or privacy fields"):
            run_file("libraflow-bronze-silver.py", [dict(ROW, email="synthetic")])

    def test_invalid_event_date(self):
        with self.assertRaises(ValueError):
            self.validate([dict(ROW, returned_at="invalid-date")])

    def test_future_event(self):
        with self.assertRaisesRegex(ValueError, "Invalid event timestamp"):
            self.validate([dict(ROW, borrowed_at="2027-01-01T00:00:00Z")])

    def test_future_update(self):
        with self.assertRaisesRegex(ValueError, "outside the extraction window"):
            self.validate([dict(ROW, updated_at="2026-12-14T18:00:00Z")])

    def test_future_export_even_when_empty(self):
        with self.assertRaisesRegex(ValueError, "closed Asia/Dhaka day"):
            self.validate([], export_date=str(date.today() + timedelta(days=2)))

    def test_count_mismatch(self):
        with self.assertRaisesRegex(ValueError, "reconciliation failed"):
            self.validate([ROW], expected_rows="2")

    def test_event_mismatch(self):
        with self.assertRaisesRegex(ValueError, "reconciliation failed"):
            self.validate([ROW], borrows="0")

    def test_empty(self):
        receipt, values = self.validate([])
        self.assertEqual((receipt["records"], receipt["borrows"], receipt["returns"]), (0, 0, 0))
        values.set.assert_any_call(key="all_borrows_in_file", value=True)

    def test_later_updates(self):
        receipt, values = self.validate([], borrows="1")
        self.assertEqual(receipt["borrows"], 1)
        values.set.assert_any_call(key="all_borrows_in_file", value=False)

    def test_future_due_date_allowed(self):
        receipt, _ = self.validate([ROW])
        self.assertEqual(receipt["records"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
