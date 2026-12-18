# Safe replay, historical recovery and data validation

Verified December 18, 2026 for [Redmine #660745](https://redmine.bjitgroup.com/issues/660745). The six runs belong to [Databricks job 1027691409186832](https://dbc-c1a34bef-fdf6.cloud.databricks.com/jobs/1027691409186832). The [sanitized API and SQL results](verification.json) include task IDs, Delta versions, row counts and query IDs. The [checkpoint readback](prod-checkpoint-readback.json) contains dates, counts and hashes only.

| Verification | Run IDs | Outcome |
| --- | --- | --- |
| December 14 replay, twice | `1036697421517615`, `77180572059817` | All four tasks succeeded both times. Bronze and Silver stayed at 15 rows and 15 distinct loan IDs. Gold stayed at three dates and 15 borrows / 8 returns. Both Bronze and Silver MERGEs inserted, updated and deleted zero rows. |
| December 4 recovery | `750631724059009` | All four tasks succeeded. Bronze and Silver each added one row. Gold added one report date and one borrow and return to the totals. |
| December 4 replay | `749500626790769` | All four tasks succeeded. Neither Bronze nor Silver added, updated or deleted any rows. Gold still had four dates and 16 borrows / 9 returns. |
| Invalid checksum | `482831215162702` | Validation rejected the file SHA-256 or size, including on retry. Bronze/Silver, Gold and dashboard refresh were skipped. |
| Invalid loan data | `287611943130524` | Validation rejected the synthetic December 7 input under the missing or duplicate loan ID / out-of-window update check. The API error groups these conditions. All three downstream tasks were skipped. |

The three production Delta tables ended at versions 10, 10 and 7 after the December 4 replay. Both failed runs started later and made no table commits. Gold can recalculate and update existing dates on a valid replay. The versioned business counts above verify that this did not duplicate any events.

Databricks query history shows the original isolated stable-key test, including its MERGEs, check queries and table cleanup. An independent one-row SQL test used the same `loan_id` match and strictly newer `updated_at` condition. It moved one distinct loan from ACTIVE with zero returns to RETURNED with one return and no insert. An identical retry affected zero rows. The scratch table was dropped and its absence verified.

## PROD checkpoint and December 7

The exporter stores its staged inputs, run IDs and date progression in SQLite on the retained PROD PVC. The exporter locks that state while running, reuses the staged bytes and Databricks idempotency key on retries, and atomically advances `next_date` after successful job validation. If a date is already complete, it returns the recorded run. The December 14 original PROD run `728752818112635` and both manual replays have the same manifest counts and SHA-256.

Read-only inspection at 05:42 UTC found ten completed dates from December 8 through December 17 and `next_date=2026-12-18`. With no active exporter job, the checkpoint file hash was identical before and after inspection. December 4 recovery and the December 14 manual replays ran through Databricks without rewinding or advancing the PROD checkpoint.

December 7 was outside this exporter’s configured coverage. The retained [December 10 checkpoint](https://redmine.bjitgroup.com/issues/660727) already showed `first_date=2026-12-08`, and the [historical exporter logs](https://redmine.bjitgroup.com/issues/660727) record its first completed date and safe retry. The live ledger agrees. S3 had zero object versions and zero delete markers under `loans/date=2026-12-07/`. The Databricks Files API confirmed that the synthetic December 7 file and its directory were absent. The available evidence cannot establish whether any loans changed that day. No historical data was created for that date.

## December 4 provenance and totals

The original is the [Checkpoint 1 PostgreSQL export](../../docs/09_Checkpoint1_Evidence.md) for December 4. The original Databricks validation run `353088600707713` ultimately succeeded. The original raw object `loans/date=2026-12-04/loans-f1680d7bbd71.jsonl` was stored in the LibraFlow S3 bucket at 03:08:38 UTC on December 7. Its saved version is `V7aKsN2CKf66_JP6lklcZbcx4co_ZIp7`. The upload date is separate from the report date.

The versioned S3 file, the original Databricks volume file and the recovery `loans-daily.jsonl` all contain the same 385 bytes and have SHA-256 `f1680d7bbd715ec93401cccb3c8c180ba3387a046d5f773ff21353174eebbc45`. The source has one RETURNED loan with both events on December 4 in Asia/Dhaka. S3’s checksum and both recovery validation results agree. The recovery manifest is evidenced by the submitted job parameters and validator output. The S3 and volume listings did not contain a standalone December 4 manifest file.

| Report date (Asia/Dhaka) | Borrowed | Returned |
| --- | ---: | ---: |
| December 4 | 1 | 1 |
| December 10 | 10 | 4 |
| December 11 | 4 | 3 |
| December 14 | 1 | 1 |
| **Total** | **16** | **9** |

Final counts were 16 Bronze and 16 Silver rows, each with 16 distinct loan IDs, and four Gold rows, one per report date. Independent SQL reconciled Silver event counts to Gold. The [published dashboard](https://dbc-c1a34bef-fdf6.cloud.databricks.com/dashboardsv3/01f1fa9cd92e15c28a901e091c300903/published) reads the two sums from `workspace.default.loans_gold_daily`. The final dashboard refresh task `1102067650179721` succeeded and returned the published URL. The new dashboard totals are verified through its dataset and refresh result. The screenshot on #660740 was captured before the recovery and shows the 15/8 baseline.

The automatic exporter-triggered execution of the extended pipeline on December 21 at 10:30 Dhaka and named reviewer access to the Databricks dashboard remain open under #660740. There was no PROD deployment, application data write or live checkpoint change during this verification.
