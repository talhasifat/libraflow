# Databricks notebook source
# DBTITLE 1,LibraFlow Silver → Gold Daily Business Report
# MAGIC %md
# MAGIC # LibraFlow Silver → Gold Daily Business Report
# MAGIC
# MAGIC Builds the Gold daily business summary (`workspace.default.loans_gold_daily`) from validated Silver loan data. Borrowing events are counted on their borrowing date and return events on their return date (Asia/Dhaka reporting timezone). The MERGE keyed on `report_date` makes repeated processing safe and prevents duplicate counting.

# COMMAND ----------

# DBTITLE 1,Build Gold daily summary from Silver
"""Gold layer: daily business report from validated Silver loan data."""

from pyspark.sql import functions as F

silver_table = "workspace.default.loans_silver"
gold_table = "workspace.default.loans_gold_daily"
zone = "Asia/Dhaka"  # established LibraFlow reporting timezone

silver = spark.table(silver_table)

# Borrowing events counted on the borrowing date, return events on the
# return date. COUNT(DISTINCT loan_id) prevents duplicate counting and the
# full outer join keeps days that have only one kind of event.
borrows = (
    silver
    .where(F.col("borrowed_at").isNotNull())
    .groupBy(
        F.to_date(F.from_utc_timestamp(F.col("borrowed_at"), zone)).alias("report_date")
    )
    .agg(F.countDistinct("loan_id").alias("books_borrowed"))
)

returns = (
    silver
    .where(F.col("returned_at").isNotNull())
    .groupBy(
        F.to_date(F.from_utc_timestamp(F.col("returned_at"), zone)).alias("report_date")
    )
    .agg(F.countDistinct("loan_id").alias("books_returned"))
)

daily_updates = (
    borrows
    .join(returns, "report_date", "full_outer")
    .select(
        "report_date",
        F.coalesce("books_borrowed", F.lit(0)).alias("books_borrowed"),
        F.coalesce("books_returned", F.lit(0)).alias("books_returned"),
        F.current_timestamp().alias("refreshed_at"),
    )
)

daily_updates.createOrReplaceTempView("gold_daily_updates")

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {gold_table} (
    report_date DATE,
    books_borrowed BIGINT,
    books_returned BIGINT,
    refreshed_at TIMESTAMP
)
""")

# MERGE keyed on report_date: repeated processing updates existing dates in
# place and inserts new ones, so re-running a batch never double counts.
spark.sql(f"""
MERGE INTO {gold_table} AS target
USING gold_daily_updates AS source
ON target.report_date = source.report_date
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
""")

print("Gold daily business report:")
spark.table(gold_table).orderBy("report_date").show()

print("Gold processing: SUCCESS")