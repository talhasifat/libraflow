# Databricks notebook source
import json
import re
from datetime import date
from hashlib import sha256
from pyspark.sql import functions as F

for name in (
    "export_path", "export_date", "sha256",
    "expected_rows", "borrows", "returns"
):
    dbutils.widgets.text(name, "")

path = dbutils.widgets.get("export_path")
day = date.fromisoformat(
    dbutils.widgets.get("export_date")
)
checksum = dbutils.widgets.get("sha256")
expected_rows = int(
    dbutils.widgets.get("expected_rows")
)

expected_path = (
    "/Volumes/workspace/default/"
    "libraflow_checkpoint1/loans/"
    f"date={day}/loans-daily.jsonl"
)

if (
    path != expected_path
    or not re.fullmatch(r"[a-f0-9]{64}", checksum)
    or expected_rows < 0
):
    raise ValueError("Invalid export parameters")

max_bytes = 8 * 1024 * 1024

with open(path, "rb") as f:
    payload = f.read(max_bytes + 1)

if (
    len(payload) > max_bytes
    or sha256(payload).hexdigest() != checksum
):
    raise ValueError("Raw file integrity check failed")

if expected_rows == 0:
    if payload.strip():
        raise ValueError("Unexpected data in empty export")
    dbutils.notebook.exit("SUCCESS: Empty daily export")

print("Raw file integrity: PASSED")

# COMMAND ----------

columns = [
    "loan_id", "book_id", "book_title",
    "status", "borrowed_at", "due_at",
    "returned_at", "created_at", "updated_at"
]

required = [
    c for c in columns if c != "returned_at"
]

timestamps = [
    "borrowed_at", "due_at", "returned_at",
    "created_at", "updated_at"
]

rows = [json.loads(line) for line in payload.splitlines()]

if len(rows) != expected_rows:
    raise ValueError("Source count mismatch")

ids = set()

for row in rows:
    if not isinstance(row, dict) or set(row) != set(columns):
        raise ValueError("Unexpected schema or privacy fields")

    for field in columns:
        value = row[field]
        if value is not None and not isinstance(value, str):
            raise ValueError(f"Invalid type: {field}")

    for field in required:
        if not row[field] or not row[field].strip():
            raise ValueError(f"Missing field: {field}")

    if row["loan_id"] in ids:
        raise ValueError("Duplicate loan ID")

    ids.add(row["loan_id"])

    if row["status"] not in ("ACTIVE", "RETURNED"):
        raise ValueError("Invalid loan status")

schema = ", ".join(f"{c} STRING" for c in columns)

raw_df = spark.createDataFrame(rows, schema=schema)

bronze_df = (
    raw_df
    .withColumn("source_file", F.lit(path))
    .withColumn("ingested_at", F.current_timestamp())
)

silver_df = bronze_df

for field in timestamps:
    converted = F.expr(f"try_cast({field} AS TIMESTAMP)")

    if silver_df.filter(
        F.col(field).isNotNull() & converted.isNull()
    ).count() > 0:
        raise ValueError(f"Invalid timestamp: {field}")

    silver_df = silver_df.withColumn(field, converted)

print("Data quality validation: PASSED")
print("Validated records:", expected_rows)

# COMMAND ----------

bronze_table = "workspace.default.loans_bronze"
silver_table = "workspace.default.loans_silver"

bronze_df.write.format("delta").mode(
    "ignore"
).saveAsTable(bronze_table)

silver_df.write.format("delta").mode(
    "ignore"
).saveAsTable(silver_table)

bronze_df.createOrReplaceTempView("bronze_updates")
silver_df.createOrReplaceTempView("silver_updates")

spark.sql(f"""
MERGE INTO {bronze_table} AS target
USING bronze_updates AS source
ON target.loan_id = source.loan_id
AND target.source_file = source.source_file
WHEN NOT MATCHED THEN INSERT *
""")

spark.sql(f"""
MERGE INTO {silver_table} AS target
USING silver_updates AS source
ON target.loan_id = source.loan_id
WHEN MATCHED
AND source.updated_at > target.updated_at
THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
""")

print("Bronze records:", spark.table(bronze_table).count())
print("Silver records:", spark.table(silver_table).count())

print("Bronze and Silver processing: SUCCESS")
