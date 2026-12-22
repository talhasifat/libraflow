# LibraFlow Databricks daily report

The three SOURCE notebooks, AI/BI definition and reset-shaped job snapshot describe the assigned deployment. Keep the originals unchanged. The exporter schedules work after volume upload. The job validates the file, merges Bronze and Silver, recomputes Gold per Asia/Dhaka report date and refreshes the dashboard on success. Gold counts distinct loan IDs by borrowing and return date. A rerun can change the refresh timestamp. Dates without either event have no row.

## New workspace

These are operator steps for an approved, empty deployment. Use Python 3.11+ with the Asia/Dhaka timezone database, an authenticated Databricks CLI profile, Unity Catalog, serverless notebook support, an authorized SQL warehouse and a private failure recipient. Check the profile and workspace identity before creating anything. Keep generated files outside the checkout.

1. In Catalog Explorer confirm the `workspace` catalog and `default` schema. Create a managed volume named `libraflow_checkpoint1` there. Grant only the necessary catalog/schema use, volume and table permissions to the job identity. The uploader needs volume write and permission to start and inspect this job. Do not grant workspace-wide management.
2. In Dashboards import `libraflow-daily-business-report.lvdash.json` into a new folder. Select the authorized warehouse and verify the dataset binding to `workspace.default.loans_gold_daily`. The table is created by the first successful Gold task. Configure publication with viewer credentials. Record the new 32-character dashboard ID. If publication requires an existing table, bootstrap the first three tasks separately on the new deployment using a verified closed date before publishing and enabling the fourth task.
3. From this directory render the deployment locally. Use a new private output directory and a new workspace folder. Review all notebook paths and the notification destination. The helper removes the original job ID and rewrites the dashboard reference.

```bash
umask 077
python3 -B handover.py prepare --folder "$FOLDER" --recipient "$RECIPIENT" \
  --dashboard "$DASHBOARD_ID" --output "$OUT"
```

4. After approval, create the workspace folder, import all three files as Python SOURCE notebooks with the exact extensionless names below, and create a job using the generated settings. Stop on any error. Never reset a shared job with the snapshot.

```bash
set -e
databricks workspace mkdirs "$FOLDER" --profile "$PROFILE"
for name in validate_loan_export process_bronze_silver process_gold; do
  databricks workspace import "$FOLDER/$name" --format SOURCE --language PYTHON \
    --file "$OUT/$name.py" --profile "$PROFILE"
done
databricks jobs create --json "@$OUT/job.json" --profile "$PROFILE"
```

5. Verify the run identity, failure notification, four ordered tasks and dashboard publication. Grant reviewers dashboard, warehouse and Gold read access. In a protected Helm overlay override `loanExport.databricksHost`, `databricksJobId`, `databricksVolume`, `bucket` and `tokenParameter` under `loanExport` as applicable. The volume must match the validator exactly. Keep the exporter suspended, provision its credential through authorized Parameter Store and follow the [export verification steps](../../docs/loan-export.md) before enabling the schedule. Never reuse the assigned job ID in a fresh workspace.

## Isolated replay from retained S3 versions

Use a separate, empty schema named `recovery_` plus 6?48 lowercase letters, digits or underscores. Create a managed volume named `raw` in that schema. Restrict the recovery job identity to this schema with no write privileges on live tables or dashboards. Use a new workspace folder and output directory. Repeat the prepare command with `--schema "$SCHEMA"` in place of `--dashboard`. Review the rewritten destinations and import as in step 4. This job has three tasks, strict daily totals and no dashboard task.

Prepare a private JSON array in ascending closed-date order. Each record requires `export_date` (YYYY-MM-DD), `key` (loans/date=YYYY-MM-DD/loans-daily.jsonl or the retained loans-<12 lowercase hex>.jsonl variant), pinned S3 `version`, lowercase `sha256`, `bytes`, `expected_rows`, `borrows` and `returns`. Use integer counts from trusted source manifests. Include idle dates where available. Run from an authorized external workstation, outside Spark.

```bash
python3 -B handover.py stage --schema "$SCHEMA" --manifest "$MANIFEST" \
  --aws-profile "$AWS_PROFILE" --region us-east-2 --bucket "$RAW_BUCKET" \
  --owner "$ACCOUNT" --workspace-profile "$PROFILE"
```

The default validates the manifest offline. For an approved transfer install `boto3` and `databricks-sdk` in a private environment and add `--write-recovery-volume`. Use version-read-only S3 access. The helper checks checksum, length and line count, uploads without overwrite and compares the downloaded bytes. A partial failure can leave staged files. Inspect them and use a new isolation scope before retrying.

The output is an array of run parameter objects. Submit one object at a time to the newly created isolated job, adding its job ID to the run-now request. Wait for all three tasks to pass before advancing. Stop on any discrepancy. Reconcile both directions of Silver business rows, distinct keys and every Gold date against a verified baseline. Follow the [rebuild and cleanup procedure](../../docs/loan-export.md) for evidence boundaries, timing, retained-version checks and disposal. No command in the helper starts a job, deletes tables or writes to S3.
