# Databricks Bronze and Silver | #660736

The notebook is the SOURCE export of the live `process_bronze_silver` task in job `1027691409186832`. It validates the path, input digest and size, count, schema, privacy allowlist, key uniqueness, statuses and timestamp conversions. Bronze merges by loan ID and source file, and Silver merges by loan ID and updates only on a newer timestamp. The upstream validator is already tracked as `infra/databricks/validate-daily-loan-export.py` and its SOURCE export matched `main`.

Review this source before the reporting job changes in #660740. The task already runs in the workspace. [Successful two-task run](https://dbc-c1a34bef-fdf6.cloud.databricks.com/jobs/1027691409186832/runs/11830530861450) · [Controlled invalid-data result](https://dbc-c1a34bef-fdf6.cloud.databricks.com/jobs/1027691409186832/runs/287611943130524)
