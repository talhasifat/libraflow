# Databricks notebook source
"""Daily parameters for the existing validate_loan_export notebook task."""

import io
import json
import re
from datetime import date, datetime, time, timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo


for name in ("export_path", "export_date", "sha256", "expected_rows", "borrows", "returns"):
    dbutils.widgets.text(name, "")

path = dbutils.widgets.get("export_path")
day = date.fromisoformat(dbutils.widgets.get("export_date"))
checksum = dbutils.widgets.get("sha256")
records, borrows, returns = (int(dbutils.widgets.get(name)) for name in ("expected_rows", "borrows", "returns"))
expected_path = f"/Volumes/workspace/default/libraflow_checkpoint1/loans/date={day}/loans-daily.jsonl"
if path != expected_path or not re.fullmatch(r"[a-f0-9]{64}", checksum) or min(records, borrows, returns) < 0:
    raise ValueError("Unexpected daily loan export parameters")

# Read the exact Volume file, including zero-byte exports.
max_bytes = 8 * 1024 * 1024
with open(path, "rb") as daily_file:
    payload = daily_file.read(max_bytes + 1)
if len(payload) > max_bytes or sha256(payload).hexdigest() != checksum:
    raise ValueError("Daily file SHA-256 or size check failed")

zone = ZoneInfo("Asia/Dhaka")
start = datetime.combine(day, time.min, zone)
end = datetime.combine(day + timedelta(days=1), time.min, zone)


if day >= datetime.now(zone).date():
    raise ValueError("Reporting date must be a closed Asia/Dhaka day")


def in_window(value):
    return value is not None and start <= datetime.fromisoformat(value) < end


ids = set()
row_borrows = row_returns = 0
for line in io.BytesIO(payload):
    row = json.loads(line)
    loan_id = row["loan_id"]
    if not loan_id or loan_id in ids or not in_window(row["updated_at"]):
        raise ValueError("Missing or duplicate loan ID, or update outside the extraction window")
    updated = datetime.fromisoformat(row["updated_at"])
    for field in ("created_at", "borrowed_at", "returned_at"):
        if row.get(field) is not None:
            event = datetime.fromisoformat(row[field])
            if event.tzinfo is None or event > updated:
                raise ValueError(f"Invalid event timestamp relative to updated_at: {field}")
    ids.add(loan_id)
    row_borrows += in_window(row["borrowed_at"])
    row_returns += in_window(row["returned_at"])

# Business totals cover the whole source snapshot, including rows updated again later.
if len(ids) != records or row_borrows > borrows or row_returns > returns:
    raise ValueError("Daily row count or business event reconciliation failed")

# A later update can omit a historical event from this incremental file.
# Gold can require exact totals for each measure fully covered by this file.
dbutils.jobs.taskValues.set(key="all_borrows_in_file", value=row_borrows == borrows)
dbutils.jobs.taskValues.set(key="all_returns_in_file", value=row_returns == returns)
if not records:
    print(f"{day}: no loans updated in the closed extraction window")

dbutils.notebook.exit(json.dumps({"date": day.isoformat(), "sha256": checksum, "records": len(ids),
                                 "borrows": borrows, "returns": returns}, sort_keys=True))
