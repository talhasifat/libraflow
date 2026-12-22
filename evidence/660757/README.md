# Task #660757 · Retained raw backfill and rebuild

**PASS · MH06 and MH08 · December 22, 2026 · Story #660755.** The isolated rebuild recovered 18 distinct Silver loans and all six Gold reporting dates from 15 retained S3 files. All nine Silver business fields matched the live baseline in both directions. The rebuilt report contained 18 borrows and 11 returns. [Rebuilt report CSV](rebuilt-daily-report.csv) · [Verified procedure](../../docs/loan-export.md#rerun-a-closed-date-or-rebuild-reporting-from-retained-raw)

## Baseline and live reruns

The live baseline contained **six** reporting dates, including December 21. The [published dashboard](dashboard-baseline.png), [Gold rows and Silver values](baseline.json) and [dashboard dataset totals](dashboard-baseline.json) agreed. Silver had 18 rows and 18 distinct loan IDs. December 14 had one RETURNED loan, one borrow and one return.

| Approved December 14 replay | Run | Silver rows / distinct IDs | Silver inserted / updated / deleted | Gold borrows / returns | Result |
|---|---|---:|---:|---:|---|
| First | [735651582211875](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/1027691409186832/run/735651582211875) | 18 / 18 | 0 / 0 / 0 | 18 / 11 | PASS |
| Second | [857241774089561](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/1027691409186832/run/857241774089561) | 18 / 18 | 0 / 0 / 0 | 18 / 11 | PASS |

Each run completed validation, Bronze/Silver, Gold and dashboard refresh. Bronze MERGE matched on loan ID and source file. Silver matched on loan ID and accepted only a strictly newer update. Both MERGEs processed one input row and changed zero rows on each run. Gold MERGE refreshed the processing timestamp on six existing dates. The digest of all nine Silver business columns and the December 14 status and event timestamps stayed identical. Gold refresh times advanced from 04:30:53 to 04:48:36 and 04:50:00 UTC. [Dashboard after reruns](dashboard-after-reruns.png) · [First comparison](after-rerun-1.json) · [First MERGE metrics](history-rerun-1.json) · [Second comparison](after-rerun-2.json) · [Second MERGE metrics](history-rerun-2.json)

## Historical backfill and stale update

Using the existing authorized AWS and Databricks profiles, the workstation retrieved the original December 4 object version `V7aKsN2CKf66_JP6lklcZbcx4co_ZIp7` from `loans/date=2026-12-04/loans-f1680d7bbd71.jsonl`, uploaded it with overwrite disabled, then read back all 385 bytes. S3, the historical manifest and the recovery volume matched SHA-256 `f1680d7bbd715ec93401cccb3c8c180ba3387a046d5f773ff21353174eebbc45`. The explicit December 4 job [979964132345324](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/979964132345324) created one distinct Silver loan and a Gold row with one borrow and one return. [Historical parameters and task results](historical-backfill.json) · [Resulting tables](historical-result.json)

For the stale-input test, a one-row correction in isolated Silver changed the book title and advanced the record timestamp by one second. The same archived input was replayed in run [857618042988380](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/857618042988380). The newer title digest and timestamp survived. Silver MERGE inserted, updated and deleted zero rows. Dropping the isolated derived tables before the subsequent rebuild removed the correction. [Before, incoming and after values](stale-proof.json) · [Delta history](stale-history.json)

## Rebuild and reconciliation

The source-verified copies of the three live notebooks used a dedicated managed volume and tables in `workspace.recovery_660757_20261222a`. The copies retained the business logic and quality gates. The temporary job ended after Gold. The [existing quality checks](../660756/quality-tests.txt) covered duplicate IDs, schema and privacy rejection, invalid dates and empty files. The rebuild explicitly dropped isolated Gold, Silver **and Bronze**, and verified that the schema contained zero tables before the first replay. Its only data inputs were the staged raw files and historical manifests. [Notebook comparison](notebook-verification.json) · [Dependency chain](isolation.json) · [DROP statements and empty schema](rebuild-start.json)

Measured time was **1246.10 seconds** (20 min 46.10 s), from 2026-12-22T04:53:03.604546+00:00 before the first isolated DROP through 2026-12-22T05:13:49.705185+00:00 when the last run returned success. That interval includes sequential job submissions, processing and polling. Staging, subsequent comparison and cleanup were outside it. No business record or reported event was lost within the retained coverage. This observation is specific to these inputs and this Free Edition run. [Timing and two-way EXCEPT ALL](rebuild-result.json)

| Asia/Dhaka date | Baseline borrows / returns | Rebuilt | Final live | Difference | Result |
|---|---:|---:|---:|---:|---|
| 2026-12-04 | 1 / 1 | 1 / 1 | 1 / 1 | 0 / 0 | PASS |
| 2026-12-10 | 10 / 4 | 10 / 4 | 10 / 4 | 0 / 0 | PASS |
| 2026-12-11 | 4 / 3 | 4 / 3 | 4 / 3 | 0 / 0 | PASS |
| 2026-12-14 | 1 / 1 | 1 / 1 | 1 / 1 | 0 / 0 | PASS |
| 2026-12-18 | 1 / 1 | 1 / 1 | 1 / 1 | 0 / 0 | PASS |
| 2026-12-21 | 1 / 1 | 1 / 1 | 1 / 1 | 0 / 0 | PASS |
| **Total** | **18 / 11** | **18 / 11** | **18 / 11** | **0 / 0** | **PASS** |

The complete Silver multisets matched using `EXCEPT ALL` on loan ID, book ID, book title, status and all five business timestamps. Rebuilt Silver contained 18 rows, 18 distinct loan IDs, the nine allowed fields and two processing fields. The two environments have different source paths and processing timestamps. The [temporary dashboard](dashboard-rebuilt.png) rendered 18 borrows and 11 returns from [isolated Gold](recovery-dashboard.json). [Report query and schema](privacy-and-report.json) · [Rebuilt query output](rebuilt-report.json) · [Final live query output](final-live.json)

## Inputs and run index

The external replay read bucket `trainee-30260-libraflow-s3-data-raw` using version-pinned S3 GetObject, the Unity Catalog Files API PUT with overwrite=false, and a Files API GET byte comparison. Each file matched the archived row count, size and manifest digest. Nine files were empty, and six carried business records. The job received the original expected rows and business totals and the explicit closed date on every invocation, including zero-row dates. All 15 validator receipts matched their manifests. [Source-to-volume transfer trace](transfer.json) · [Per-date receipts](rebuild-receipts.json)

| Retained date | Input rows | Expected borrows / returns | Isolated rebuild run | Result |
|---|---:|---:|---|---|
| 2026-12-04 | 1 | 1 / 1 | [709300352871081](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/709300352871081) | PASS |
| 2026-12-08 | 0 | 0 / 0 | [643087948119635](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/643087948119635) | PASS |
| 2026-12-09 | 0 | 0 / 0 | [297775587807444](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/297775587807444) | PASS |
| 2026-12-10 | 10 | 10 / 4 | [851280167175079](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/851280167175079) | PASS |
| 2026-12-11 | 4 | 4 / 3 | [873147183357524](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/873147183357524) | PASS |
| 2026-12-12 | 0 | 0 / 0 | [534666193740437](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/534666193740437) | PASS |
| 2026-12-13 | 0 | 0 / 0 | [131625079727261](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/131625079727261) | PASS |
| 2026-12-14 | 1 | 1 / 1 | [659236058731119](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/659236058731119) | PASS |
| 2026-12-15 | 0 | 0 / 0 | [293999935280543](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/293999935280543) | PASS |
| 2026-12-16 | 0 | 0 / 0 | [1079026222826084](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/1079026222826084) | PASS |
| 2026-12-17 | 0 | 0 / 0 | [600793263287530](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/600793263287530) | PASS |
| 2026-12-18 | 1 | 1 / 1 | [25990897543997](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/25990897543997) | PASS |
| 2026-12-19 | 0 | 0 / 0 | [870211624409735](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/870211624409735) | PASS |
| 2026-12-20 | 0 | 0 / 0 | [244819712510575](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/244819712510575) | PASS |
| 2026-12-21 | 1 | 1 / 1 | [345872119722613](https://dbc-c1a34bef-fdf6.cloud.databricks.com/?o=7474649843224394#job/617406529488186/run/345872119722613) | PASS |

December 4 is an individually retained historical export. The daily ledger covers December 8–21 inclusive. The inventory supplies no raw objects for December 5–7. No activity or loss estimate is inferred for those dates or for changes never captured by an incremental export.

## Integrity, cleanup and normal operation

The before/after inventories matched across all 15 object versions, keys, ETags, available S3 checksums, modification times and sizes, with zero delete markers. The recovery workflow issued only S3 reads. Its data-plane writes went to the dedicated Databricks resources, apart from the two approved normal live reruns. It had no PostgreSQL write step. Two read-only samples during and after the rebuild showed the same loan counters (17 inserts, 37 updates, zero deletes). The exporter remained enabled at 10:30 Asia/Dhaka on weekdays with concurrency policy Forbid. [Before inventory](raw-before.json) · [After inventory](raw-after.json) · [Production readback](normal-operation.json)

The temporary draft, recovery job, notebook copies, volume, tables and schema were removed. A fresh query confirmed the live report stayed at 18 borrows and 11 returns. Use the saved task receipts if the deleted job’s run links expire. [Draft removal](draft-cleanup.json) · [Cleanup](cleanup.json) · [Live report after cleanup](post-cleanup-live.json)
