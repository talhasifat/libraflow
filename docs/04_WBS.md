# Work Breakdown Structure (WBS)

**Version 1.0 | 4 December 2026 | Document 2 | Historical planning baseline**

> Dec 23 cross-reference only. Original scope, estimates and dates remain below. Use the [checkpoint review](checkpoint-04.md) for implemented controls, the instructor-confirmed SLO and measured limits.

**Project:** LibraFlow | **Engineer:** Talha Hossain SIfat | **Trainee ID:** 30260  
**Revision:** 04 December 2026 | **Timezone:** Asia/Dhaka | **Status:** Revised for review; lead approval pending.

## 1. Work packages and effort

This WBS is the summary of [the full monthly Redmine plan](08_Redmine_Monthly_Plan.md). The plan contains the actual issue descriptions, dates, parent keys and acceptance evidence. Use it as the single source for proposed task allocations. Existing Redmine IDs and history are retained. Earlier individual estimates/dates are proposed reconciliation only, not actual logs. Work is divided into one-day-or-shorter Tasks.

| Work package | Working days | Planned hours | Checkpoint / outcome |
|---|---:|---:|---|
| W1 | 4 | 32 | Plan and local app, CP1 data path |
| W2 | 5 | 40 | Both Kubernetes environments |
| W3 | 4 | 32 | Safe release and health |
| W4 | 7 | 56 | Recovery, security and data (CP4: Dec 24); freeze and handover (Dec 28–30) |
| **Total** | **20** | **160** | **30 Dec** |

## 2. Daily task breakdown

### W1 · Plan the engagement and run the application locally

| Date | Story / task key | Task | Est. h |
|---|---|---|---:|
| Dec 01 | W1-S1-T01 / #658905 | Select and register LibraFlow | 2 |
| Dec 01 | W1-S1-T02 / #658911 | Initialize the private GitHub repository | 4 |
| Dec 01 | W1-S1-T03 | Verify Redmine project setup | 2 |
| Dec 02 | W1-S2-T01 / #659106 | Analyze project guidelines and documentation standards | 2 |
| Dec 02 | W1-S2-T02 / #659108 | Prepare the Business Requirements Document | 3 |
| Dec 02 | W1-S2-T03 / #659110 | Prepare the Project Plan | 3 |
| Dec 03 | W1-S3-T01 | Build and configure the local Compose stack | 4 |
| Dec 03 | W1-S3-T02 | Test local workflows and capture the resource baseline | 2 |
| Dec 03 | W1-S3-T03 | Prepare technical design and work breakdown | 2 |
| Dec 04 | W1-S4-T01 | Validate direct Databricks upload from loan data | 2 |
| Dec 04 | W1-S4-T02 | Complete the S3 and Databricks job feasibility test | 3 |
| Dec 04 | W1-S4-T03 | Finalize planning documents and monthly Redmine plan | 2 |
| Dec 04 | W1-S4-T04 | Present Checkpoint 1 evidence and record feedback | 1 |
| | | **Subtotal** | **32** |

### W2 · Build and deploy DEV and PROD

| Date | Story / task key | Task | Est. h |
|---|---|---|---:|
| Dec 07 | W2-S1-T01 | Resolve outstanding Checkpoint 1 findings | 2 |
| Dec 07 | W2-S1-T02 | Create the reproducible DEV virtual machine | 3 |
| Dec 07 | W2-S1-T03 | Create base Kubernetes workloads and DEV settings | 3 |
| Dec 08 | W2-S2-T01 | Provision network and infrastructure state from code | 4 |
| Dec 08 | W2-S2-T02 | Provision IAM, ECR and the production node | 4 |
| Dec 09 | W2-S3-T01 | Publish images and deploy DEV from code | 4 |
| Dec 09 | W2-S3-T02 | Deploy PROD with restricted ingress and secrets | 4 |
| Dec 10 | W2-S4-T01 | Measure production resource use and tune replicas | 4 |
| Dec 10 | W2-S4-T02 | Automate working-day startup and shutdown | 4 |
| Dec 11 | W2-S4-T03 | Verify both environments can be rebuilt | 4 |
| Dec 11 | W2-S4-T04 | Demonstrate Checkpoint 2 and resolve findings | 4 |
| | | **Subtotal** | **40** |

### W3 · Automate safe releases and make health visible

| Date | Story / task key | Task | Est. h |
|---|---|---|---:|
| Dec 14 | W3-S1-T01 | Configure Jenkins and detect affected services | 4 |
| Dec 14 | W3-S1-T02 | Automate tests, image build and security gate | 4 |
| Dec 15 | W3-S2-T01 | Deploy and validate the exact image in DEV | 4 |
| Dec 15 | W3-S2-T02 | Automate PROD promotion and rollback | 4 |
| Dec 17 | W3-S3-T01 | Collect service logs and health metrics | 4 |
| Dec 17 | W3-S3-T02 | Configure service-level measures and alerts | 4 |
| Dec 18 | W3-S4-T01 | Test independent release and zero-interruption rollback | 4 |
| Dec 18 | W3-S4-T02 | Demonstrate Checkpoint 3 and resolve findings | 4 |
| | | **Subtotal** | **32** |

### W4 · Prove recovery, security, data flow and complete handover

#### Checkpoint 4 work (Dec 21–24)

| Date | Story / task key | Task | Est. h |
|---|---|---|---:|
| Dec 21 | W4-S1 / [#660752](https://redmine.bjitgroup.com/issues/660752) | Restore database backups and verify library consistency | 3 |
| Dec 21 | W4-S1 / [#660753](https://redmine.bjitgroup.com/issues/660753) | Rehearse a controlled production failure and measure recovery | 1 |
| Dec 21 | W4-S1 / [#660754](https://redmine.bjitgroup.com/issues/660754) | Review least access, secrets and network restrictions | 2 |
| Dec 21–23 | W4-S1 / [#663647](https://redmine.bjitgroup.com/issues/663647) | Verify infrastructure reproducibility and finalize rebuild runbook | 2 |
| Dec 21 | W4-S2-T01 | Automate the daily loan export and Databricks processing | 4 |
| Dec 22 | W4-S2-T02 | Validate and publish daily loan metrics | 4 |
| Dec 23 | W4-S2-T03 | Prove reruns, backfills and rebuilds | 4 |
| Dec 24 | W4-S4-T01 | Finalize operating, recovery and cost documents | 4 |
| Dec 24 | W4-S4-T02 | Demonstrate Checkpoint 4 and resolve findings | 4 |
| | | **Listed CP4 task estimates** | **28** |

The 32 h CP4 planning capacity is separate from the listed Redmine task estimates. The instructor-requested timed rebuild remains outstanding and lead acceptance of the evidence-and-runbook alternative is pending.

#### Finalization and handover (Dec 28–30) — W4 continued

| Date | Story / task key | Task | Est. h |
|---|---|---|---:|
| Dec 28 | W4-S5-T01 | Resolve approved defects after feature freeze | 4 |
| Dec 28 | W4-S5-T02 | Review handover documents and cleanup sequence | 4 |
| Dec 29 | W4-S5-T03 | Finalize the release declaration and presentation | 4 |
| Dec 29 | W4-S5-T04 | Rehearse the final handover using the frozen release | 4 |
| Dec 30 | W4-S6-T01 | Present and defend the finished platform | 4 |
| Dec 30 | W4-S6-T02 | Destroy resources and complete project closure | 4 |
| | | **Finalization subtotal** | **24** |
| | | **Listed W4 task estimates (28 + 24)** | **52** |

## 3. Scheduling rules

Saturday/Sunday and Dec 16 and 25 are non-working days. The Day 1–2 original estimate was 16 h and actual time 16 h 30 min; do not overwrite that record. Day 3 completion timing and actual hours are unknown. Day 4 data work: 5 h planned; documents/evidence/checkpoint: 3 h planned. No further AWS creation until user approval. The plan contains exactly four Epics. W4 includes the finalization and closure Stories; its due date is Dec 30, but CP4 deliverables remain due Dec 24. No additional development week or checkpoint is created. The full S3/job path is a CP1 requirement; contingency on Dec 7 is not an approved extension. Confirm CP1 outcome and replan if needed. Daily controls, evidence, cost checks and actual time are in the full plan.

Sources: R §§2–8; T §§1–6; H §§2,5–8; Day 4 user report.
