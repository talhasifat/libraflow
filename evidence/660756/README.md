# Task #660756 · Report totals, quality gates and failure email

**PASS · MH08 · Story #660755 · December 22, 2026.** The December 14 business report reconciled from PostgreSQL to the published dashboard. Two controlled failures delivered distinct inbox messages. The valid replay completed all four job tasks.

## December 14 reconciliation

The closed Asia/Dhaka day runs from December 13 at 18:00 UTC inclusive to December 14 at 18:00 UTC exclusive. PostgreSQL counts records by `updated_at`, borrows by `borrowed_at` and returns by `returned_at`. The retained export contains one updated loan with both events in this window. It is 376 bytes and matches the original job manifest SHA-256. The table gives expected and observed values in the order named in each row.

| Comparison | Expected | Observed | Difference | Result |
|---|---:|---:|---:|---|
| Original exporter manifest vs. live PostgreSQL, records / borrows / returns | 1 / 1 / 1 | 1 / 1 / 1 | 0 / 0 / 0 | PASS |
| PostgreSQL vs. retained incremental S3 file, records / borrows / returns | 1 / 1 / 1 | 1 / 1 / 1 | 0 / 0 / 0 | PASS |
| Raw vs. Bronze input partition, records / distinct IDs / borrows / returns | 1 / 1 / 1 / 1 | 1 / 1 / 1 / 1 | 0 / 0 / 0 / 0 | PASS |
| Bronze vs. Silver, updated records / distinct updated IDs / daily borrows / daily returns | 1 / 1 / 1 / 1 | 1 / 1 / 1 / 1 | 0 / 0 / 0 / 0 | PASS |
| Silver vs. Gold, date rows / borrows / returns | 1 / 1 / 1 | 1 / 1 / 1 | 0 / 0 / 0 | PASS |
| Gold vs. December 14 dashboard row, borrows / returns | 1 / 1 | 1 / 1 | 0 / 0 | PASS |
| Five Silver event dates vs. unfiltered dashboard after recovery, borrows / returns | 17 / 10 | 17 / 10 | 0 / 0 | PASS |

[Original manifest and replay history](../660745/verification.json) · [PostgreSQL query, output and schedule](source.json) · [Versioned S3 object measurements](s3.json) · [Bronze and Silver SQL](layers.json) · [All Silver-to-Gold dates](all-dates.json) · [Dashboard measures](dashboard-measures.json) · [Published daily summary capture](dashboard-daily.png) · [Published dashboard](https://dbc-c1a34bef-fdf6.cloud.databricks.com/dashboardsv3/01f1fa9cd92e15c28a901e091c300903/published)

Bronze keeps each loan once per input file. Silver keeps the latest version per business ID. Gold counts distinct borrowing and return events on their own local dates. An incremental file can omit a historical event when its loan was updated again later. The unfiltered dashboard sums five Gold dates. Zero-event days contribute zero and have no Gold row.

## Gates exercised

The validator now rejects open or future report days and events later than the record update. A future contractual due date remains valid. Gold checks candidate figures before writing. It rejects totals above the source and requires equality for each measure fully covered by the file. Set the job run parameter `verify_complete_date=true` on a completed-date replay to require equality for both measures even on partial extracts. Normal catch-up can have fewer events in Silver while later updates are pending. The validator's exporter receipt retains its existing schema.

The [14 controlled cases](quality-tests.txt) exercised the production notebook code with in-memory files. They covered duplicate IDs, missing required fields, invalid types, unknown statuses, privacy fields, invalid dates, future events and updates, a future report date, count and event mismatches, a valid future due date, an empty day and a partial incremental extract. The Bronze rejection cases ran before Spark writes. The [live Silver schema](silver-columns.json) contains the nine allowlisted export fields and two ingestion fields. The [December 20 empty-day run](empty-day.json) recorded zero source updates, borrows and returns and completed all four tasks.

## Live failure and recovery evidence

| Scenario | Databricks run | Outcome |
|---|---|---|
| December 14, expected two rows for a verified one-row file | [1112990089810553](https://dbc-c1a34bef-fdf6.cloud.databricks.com/jobs/1027691409186832/runs/1112990089810553) | Validator rejected the source-count mismatch on both attempts. All three dependents skipped. [Task errors](quality.json) |
| December 7, missing test input | [926530143512938](https://dbc-c1a34bef-fdf6.cloud.databricks.com/jobs/1027691409186832/runs/926530143512938) | File open raised FileNotFoundError before row validation on both attempts. All three dependents skipped. [Task errors](execution.json) |
| December 14, inflated total on a completed-date replay | [145395996966269](https://dbc-c1a34bef-fdf6.cloud.databricks.com/jobs/1027691409186832/runs/145395996966269) | Gold rejected source borrows 2 against candidate 1 before its write. Dashboard refresh skipped. [Task error](gold-mismatch.json) |
| December 14, valid strict replay | [517424084809586](https://dbc-c1a34bef-fdf6.cloud.databricks.com/jobs/1027691409186832/runs/517424084809586) | All four tasks succeeded at 04:23:40 UTC. The validator returned one record, one borrow and one return. [Recovery tasks](recovery.json) |

The three tests changed run parameters only. They created no retained raw object, fixture row or persistent job parameter. All five Gold rows and their refresh timestamps matched the baseline after each failure. Recovery advanced only the refresh timestamp across these five rows. [Baseline](before.json) · [After count failure](after-quality.json) · [After execution failure](after-execution.json) · [After Gold rejection](after-gold-mismatch.json) · [After recovery](after-recovery.json) · [Dashboard before recovery](dashboard-before-recovery.png) · [Recovered dashboard](dashboard-recovered.png)

Gmail showed the December 14 count-failure receipt at 10:15 Dhaka and the missing-file receipt at 10:16 Dhaka on December 22. The owner confirmed receipt. Opening each message's Databricks link reached its corresponding failed run. The email preview gives the run ID, failed status, start time and duration. The linked parameters, task states and error provide the reporting date, failed step and reason. [Sanitized inbox readback](failure-emails.json) · [Notification count and dashboard definition](dashboard.json)

The weekday CronJob was enabled at 10:30 Asia/Dhaka. The tests used the existing workspace job and retained inputs, with no EC2 lifecycle or CP3 monitoring changes.

The normal December 22 CronJob dispatched at 04:30:00 UTC. Kubernetes Job `libraflow-loan-export-29965230` logged Databricks run `1092765857654222` and completed at 04:31:32 UTC. The December 21 input added one borrow and one return. All four tasks succeeded. The dashboard advanced to **18 borrows / 11 returns** and December 14 remained **1 / 1**. [Scheduled run](scheduled-followup.json) · [Updated Gold rows](after-next-export.json) · [Updated dashboard cards](dashboard-next-export.png)
