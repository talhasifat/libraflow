# Project Plan

**Project:** LibraFlow · **Revision:** 03 December 2026 · **Status:** Proposed update\
**Redmine:** #659110 (previous plan submitted; this revision not yet submitted)

## 1. Objective and delivery method

Deliver a secure and reproducible production platform for the existing application through four evidence-based checkpoints and a final handover. Profile the app, provision the environments, automate releases and monitoring, verify recovery, security and the data pipeline, then freeze and hand over. The [editable Architecture v1.6 diagram](../architecture/LibraFlow_Architecture_v1.6.xml) is the proposed design baseline.

## 2. Milestone schedule

| Working period | Epic / outcome | Exit evidence |
|---|---|---|
| Dec 1–4 | W1 · Plan the engagement and run the application locally (#658901) | Local app proof, BRD/WBS/plan/spec v1, Redmine plan, Databricks account and tested path |
| Dec 7–11 | W2 · Build and deploy DEV and PROD | IaC, Kubernetes workloads, resource tags and names, rebuild proof, capacity results |
| Dec 14–18 (Dec 16 holiday) | W3 · Automate safe releases and make health visible | Same-digest service release, approved promotion, zero-downtime rollback test, health/alert/SLO evidence |
| Dec 21–24 | W4 · Prove recovery, security, data flow and handover readiness | Restore/drill report, least privilege tests, daily dashboard/rerun/rebuild, costs, final docs |
| Dec 28 | Feature freeze | Only fixes, docs and cleanup allowed |
| Dec 29 | Final freeze | Final release tag, release declaration and <=8 slides |
| Dec 30 | Presentation and project closure | Live demo, destroy, cleanup proof, reflection, final time entries |

No work on Dec 16 and Dec 25; stop servers before holidays. Daily stop/start continues throughout the engagement. Closure activities must be tracked in the Redmine structure agreed with the lead without inventing an extra weekly epic.

## 3. Current status and immediate plan

Epic #658901 shows 16 h estimated and 16 h 30 min spent for Days 1–2. Application selection #658905 is Resolved, and repository setup #658911 is Submitted. Under Story #659105, guideline analysis #659106, BRD #659108 and Project Plan #659110 are Submitted. The local Day 2 documents include a companion WBS for #659110. Confirm which WBS tasks are already tracked in Redmine and whether the lead has approved the submitted documents.

Day 3 proposed separate Story under #658901: complete technical planning and validate application readiness. See [WBS](04_WBS.md) for the six proposed tasks totaling 8 h. Prioritize local execution and Databricks feasibility early because both are required for tomorrow's checkpoint. Capture initial Docker resource profile if time allows; the full K3s/EC2 capacity test belongs in Week 2. Verify actual status and time rather than backfilling estimates as results.

## 4. Dependencies and acceptance gates

- Local execution and inventory precede Dockerfiles, resource requests and service-specific ECR creation.
- Assigned region/CIDR and IAM permission confirmation precede Terraform apply. Bootstrap must wait for SSM/K3s readiness before deployment.
- Initial data path test is Week 1; production scheduling and reliability proof are Week 4.
- Production replica target depends on actual node allocatable resources and peak usage with a surge pod, scheduled jobs and monitoring. Resolve capacity shortfalls without exceeding AWS constraints.
- DEV tests, image scan, digest verification and approval precede PROD deployment. Failed PROD tests trigger rollback; record continuous availability.

## 5. Risks and mitigation

| Risk | Response / trigger |
|---|---|
| 4 GiB node cannot fit two replicas and surge | Measure per workload, serialize releases, tune runtime/cache and limits, retest; escalate if target cannot fit |
| Dynamic IPv4 and TLS mismatch | Discover address after start; use validated trusted client/TLS strategy; no EIP |
| IAM or SSM permission denied | Verify tags, prefix, boundary and policy; report exact error early |
| K3s job access to node role | Design restricted credentials, isolate IMDS, verify denied cross-job access |
| Expiring ECR authentication | Implement startup and periodic refresh or credential provider; test after overnight stop |
| Databricks quota / upload failure | Week 1 full path test, small incremental batch, retry and alert; preserve raw file |
| Backup or shutdown interrupts data processing | Backup/export before shutdown, verify success, catch up failed dates |
| Single node lost | Rebuild and restore from off-node backup, measure RTO/RPO; no HA claim |
| Deadline or evidence gap | Report early in Redmine, replan dependencies, prioritize required proof |

## 6. Governance and reporting

Keep one private repository and one Epic per week; Stories describe outcomes, Tasks <=8 h. Start of day plan, at most 1–2 active tasks, end-of-day actual/AI time, % done, evidence and commit links. Weekly Wiki is concise Done/Next/Blockers; checkpoint evidence pages link to tests, documents and pipelines. Reconcile Epic #658901 due Dec 2 and displayed 100% with outstanding work; do not overwrite trainer review statuses. Use ADRs for important choices. All projected hours/costs are estimates until recorded; inspect Cost Explorer twice weekly, report current and estimated monthly costs and destroy everything at handover.

**Sources:** H §§2,5–8; R §§2–8; A §5; D §§1–6; T §§1–6; M and V.

Day 2 design artifacts are available in the [v1.3 editable diagram](../architecture/LibraFlow_Architecture_v1.3.drawio), [architecture preview](../architecture/LibraFlow_Architecture_v1.3_preview.png) and [Jenkins flow preview](../architecture/LibraFlow_Jenkins_Flow_v1.3_preview.png).
