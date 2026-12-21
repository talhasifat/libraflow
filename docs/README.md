# LibraFlow | Week 1 planning and evidence package

Use the main `docs/` paths for active documentation and the [CP3 correction index](../evidence/checkpoint-03/corrections/README.md) for current verification. The [Week 1 drafts](planning/README.md) preserve the earlier planning package.

**BJIT Academy — YSD Batch 6 | DevOps & Cloud Engineering**  
**Engineer:** Talha Hossain SIfat | **Trainee ID:** 30260  
**Revision:** 04 December 2026 | Architecture v1.7 | Asia/Dhaka  
**Status:** Revised for engineering lead review; not yet submitted or accepted.

## 1. Package contents

| File | Purpose | Current status |
|---|---|---|
| [01_Guidelines_Analysis.md](01_Guidelines_Analysis.md) | Official rules, traceability and compliance | Prior #659106 Submitted; revised |
| [02_BRD.md](02_BRD.md) | Client requirements and acceptance evidence | Prior #659108 Submitted; revised |
| [03_Project_Plan.md](03_Project_Plan.md) | Milestones, risks, dependencies and controls | Prior #659110 Submitted; revised |
| [04_WBS.md](04_WBS.md) | Work breakdown and estimates | Revised; reconcile existing issues |
| [05_Technical_Specification_v1.md](05_Technical_Specification_v1.md) | Actual local baseline and target design | Revised; deployment pending |
| [06_Decision_Records.md](06_Decision_Records.md) | ADRs 001–020 | Revised; lead review pending |
| [07_Week1_Wiki.md](07_Week1_Wiki.md) | Weekly Done / Next / Blockers | Ready to copy into Redmine |
| [08_Redmine_Monthly_Plan.md](08_Redmine_Monthly_Plan.md) | 46 dated Tasks, 18 Stories, 4 Epics | Prepared; live issue creation unverified |
| [09_Checkpoint1_Evidence.md](09_Checkpoint1_Evidence.md) | Checkpoint proof and remaining gaps | Ready to add actual links and submit |
| [10_Review_Report.md](10_Review_Report.md) | Section-by-section review and corrections | Internal review, not an acceptance test |
| [LIBRAFLOW_MASTER_CONTEXT.md](LIBRAFLOW_MASTER_CONTEXT.md) | Shared project context with latest facts and prior history | Replacement proposed |
| [Architecture v1.7 XML](architecture/LibraFlow_Architecture_v1.7.xml) | Editable diagrams.net: target architecture, release flow, data status | Proposed platform, reported local/data evidence |

## 2. Submission and use

The four CP1 planning documents are BRD, WBS, Project Plan and Technical Specification v1. Link them, the diagram, ADRs and evidence page to existing Redmine issues. This README describes the documentation package; do not overwrite the actual application repository README or its service/ECR mapping. Review diffs before merging into `D:\LibraFlow` and preserve submitted history. Replace the project master context with the revised master after review. Actual source, raw test logs, commit IDs and live Redmine/AWS systems were not inspected. No ticket was created, no AWS resource was provisioned and no document was submitted by this review.

The local eight-container stack and direct Databricks feasibility test passed (user-reported). Full CP1 S3 retention + defined job proof remains open. Show actual evidence and record lead feedback, not a blanket claim that CP1 passed.

## 3. Calendar

Dec 1–4, 7–11, 14–15, 17–18, 21–24 and 28–30 are working days. Saturday/Sunday and Dec 16/25 are off. The 160 h plan (20 × 8) is a proposed effort budget, not actual attendance. The four Epics align to the four checkpoints. W4 includes Dec 21–24 checkpoint work (32 h) and Dec 28–30 finalization and handover (24 h), totaling 56 h; Checkpoint 4 remains due Dec 24. See full monthly plan for exact task hierarchy, estimates and acceptance criteria.

## 4. Source register

- H: `YSD6_DevOps_Final_Project_Handbook.pdf`, §§1–10.
- A: `YSD6_DevOps_Final_Project_AWS_Guideline.pdf`, §§1–5.
- D: `YSD6_DevOps_Final_Project_Data_Engineering_Guideline.pdf`, §§1–6.
- R: `YSD6_DevOps_Final_Project_Redmine_Guideline.pdf`, §§1–8.
- T: `YSD6_DevOps_Final_Project_Deliverables_and_Timeline.pdf`, §§1–6.
- M: supplied Day 3 master context and Day 4 user updates, including measurements and Databricks test; previous Redmine statuses reported in Day 3 master.
- V: supplied `LibraFlow_Architecture_v1.6.xml`, pages 01–02; updated to v1.7.

The previous mini-project PDFs could not be located in this project's accessible files or Library. The style follows the supplied Markdown documents and the current official final-project guidance. Exact previous mini-project formatting cannot be certified. Current final-project rules take precedence.
