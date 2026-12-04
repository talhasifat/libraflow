# Checkpoint 1 — Evidence Page

**Project:** LibraFlow | **Engineer:** Talha Hossain SIfat | **Trainee ID:** 30260  
**Revision:** 04 December 2026 | **Timezone:** Asia/Dhaka | **Status:** Revised for review; lead approval pending.

**Due:** Friday, 04 December 2026 | **Parent Epic:** #658901

## 1. Summary

Local application execution passed, and planning documents are revised for review. The Databricks direct upload/SQL feasibility test passed, but the required S3 retention and processing job are not yet proven. Lead approval is not recorded. Attach actual logs/screenshots/commit links to the existing Tasks before closing them.

## 2. Required deliverables

| Deliverable | Status | Evidence / action |
|---|---|---|
| Local application | Passed (reported) | `docker compose up --build --wait`; eight healthy containers; two concurrent workflows. Attach health, UI and workflow logs. |
| BRD | Prior Submitted; revised | [BRD](02_BRD.md) #659108; attach current commit/link. |
| WBS | Revised draft | [WBS](04_WBS.md); confirm existing issue before creating another. |
| Project Plan | Prior Submitted; revised | [Plan](03_Project_Plan.md) #659110; attach current commit/link. |
| Technical Specification v1 | Revised draft | [Specification](05_Technical_Specification_v1.md), [architecture](architecture/LibraFlow_Architecture_v1.7.xml), [ADRs](06_Decision_Records.md). |
| Redmine monthly plan | Prepared, not entered here | [Monthly plan](08_Redmine_Monthly_Plan.md); reconcile existing IDs, parent dates/status and missing issues. |
| Databricks account | Created (reported) | Account/volume screenshot without credentials. |
| Full data path | Partial only | Direct export, volume and SQL passed; S3 raw object, repeatable exporter and processing job pending. |

## 3. Local and data evidence

- Local URL `http://127.0.0.1:8080`; five app Dockerfiles and eight containers. Attach image/health output and the passing end-to-end test logs. See full memory/image table in the specification. Idle 605.5 MiB; sum of individual sampled peaks 640.4 MiB (not a concurrent total). No Kubernetes capacity proof yet.
- Eight sample books, librarian admin access tested; borrow replay returns HTTP 200. Attach redacted test evidence, not credentials or `.env.librarian` contents.
- Source: `loans_db.public.loans`; read-only query. The Atlas of Quiet Places borrowed 09:55:24 and returned 09:55:34 on Dec 4 (Asia/Dhaka). Source counts: 1 loan row, 1 borrow, 1 return, 1 RETURNED status.
- Databricks volume: `workspace.default.libraflow_checkpoint1`; file: `/Volumes/workspace/default/libraflow_checkpoint1/loans/date=2026-12-04/loans-f1680d7bbd71.jsonl`.
- Downloaded file SHA-256 matched local export (digest value not supplied). Databricks SQL: 1 loan row, 1 borrow, 1 return, 1 RETURNED status. SQL statement ID `01f1ef98-c3be-1b08-b26c-f36e7e1903c0`. Attach redacted SQL results and checksum output.
- Missing full path evidence: IaC plan/apply, private S3 object key and file match, defined processing job run ID/output, repeatable date exporter and reconciliation. Do not claim these are complete.

## 4. Demonstration outline (about 15 minutes)

1. Show application running locally and demonstrate a short borrow/return workflow.
2. Explain BRD and ten client requirements, architecture, four checkpoints and monthly schedule.
3. Show Docker measurement evidence and why replica sizing must be tested in Week 2.
4. Show Databricks volume, checksum and SQL result; disclose pending S3/job step, or attach real proof if completed before the checkpoint.
5. Record feedback, acceptance or missed-checkpoint recovery plan; update actual time and AI contribution, then link evidence.

**Lead decision:** Pending. **Actual hours:** Enter only verified logs. **Evidence links:** Add actual Redmine/commit/test links; none fabricated in this package.
