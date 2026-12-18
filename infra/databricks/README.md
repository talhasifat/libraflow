# LibraFlow Databricks daily report

Redmine #660740. The files in this directory mirror the existing workspace implementation. They use the same SOURCE notebook export convention as the daily validator.

| File | Workspace object |
| --- | --- |
| libraflow-silver-gold.py | The Gold notebook that builds workspace.default.loans_gold_daily from validated Silver loans |
| libraflow-daily-business-report.lvdash.json | The AI/BI dashboard definition exported from dashboard 01f1fa9cd92e15c28a901e091c300903 |
| libraflow-loan-report-job.json | Reset-shaped snapshot of existing job 1027691409186832 and its four-task dependency chain |

The PROD exporter uploads the verified file to the Unity Catalog volume before requesting job 1027691409186832. The job accepts export_path, export_date, sha256, expected_rows, borrows and returns. It runs validate_loan_export, process_bronze_silver, process_gold and refresh_daily_report_dashboard in that order. Each dependent task requires success upstream. The job records one failure-email recipient and relies on the exporter for scheduling. The existing Bronze/Silver notebook is a workspace dependency of this job.

The Gold notebook counts distinct loan IDs separately by borrowing date and return date in Asia/Dhaka. A date with only one event type has zero in the other column. Gold merges by report date, so unchanged Silver data preserves the same counts on rerun and refreshes the reporting timestamp. Dates with zero events have no row. The notebook reads the current Silver table each time, so its date summary is recalculated across the available history.

To compare releases, use the existing Databricks CLI and the approved workspace profile to read the job, export the Gold notebook as SOURCE and export the dashboard definition. In the job JSON, substitute the approved absolute workspace notebook directory for {{NOTEBOOK_DIRECTORY}} and the approved private failure recipient for {{FAILURE_EMAIL}} when preparing a reviewed deployment. Keep the same job ID and task keys. The saved JSON is a definition snapshot and this synchronization did not apply it to the workspace.

The published dashboard uses viewer credentials. Verify an authorized reviewer has dashboard access and the corresponding Gold table and SQL warehouse access before relying on the link for sign-off.
