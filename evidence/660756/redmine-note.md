## Task #660756 · MH08 · PASS

December 22, 2026. The December 14 Asia/Dhaka reporting window reconciled across PostgreSQL, retained S3, Bronze, Silver, Gold and the published dashboard. One updated loan accounted for one borrow and one return. All differences were zero. Fourteen controlled notebook cases passed, including duplicate IDs, required fields, invalid values and dates, privacy and empty extracts.

The row-count rejection (1112990089810553), missing-file failure (926530143512938) and Gold total rejection (145395996966269) preserved all five published rows and refresh timestamps. Gmail received the first two alerts at 10:15 and 10:16 Dhaka. Each email linked to its failed run, where the reporting date, step and error were verified. [Inbox evidence](https://github.com/talhasifat/libraflow/blob/6c22f58/evidence/660756/failure-emails.json)

Recovery 517424084809586 passed all four tasks and refreshed the dashboard at 17 borrows and 10 returns. The normal 10:30 exporter subsequently processed December 21 in run 1092765857654222. The dashboard advanced to 18 borrows and 11 returns. December 14 stayed at 1 and 1. [Recovery run](https://dbc-c1a34bef-fdf6.cloud.databricks.com/jobs/1027691409186832/runs/517424084809586) · [Scheduled run](https://dbc-c1a34bef-fdf6.cloud.databricks.com/jobs/1027691409186832/runs/1092765857654222)

The inbox preview gives the run ID and failed status. Diagnosis requires opening the linked run. The completed-date replay required exact totals for both measures. During catch-up, previously updated loans can contribute events when later files arrive.

Story branch `feature/660755-data-reliability-cost-controls`. [Gate changes and regression cases, 60126b2](https://github.com/talhasifat/libraflow/commit/60126b2) · [Reconciliation, screenshots and run evidence, 6c22f58](https://github.com/talhasifat/libraflow/tree/6c22f58/evidence/660756)
