# Project Plan

**Version 1.0 | 4 December 2026 | Document 3 | Historical planning baseline**

> Dec 23 cross-reference only. Original scope, estimates and dates remain below. Use the [checkpoint review](checkpoint-04.md) for implemented controls, the instructor-confirmed SLO and measured limits.

**Project:** LibraFlow | **Engineer:** Talha Hossain SIfat | **Trainee ID:** 30260  
**Revision:** 04 December 2026 | **Timezone:** Asia/Dhaka | **Status:** Revised for review; lead approval pending.  
**Redmine:** #659110 (previous plan submitted; this revision not yet submitted)

## 1. Objective and delivery method

Deliver a secure and reproducible production platform for the existing application through four evidence-based checkpoints and a final handover. Work in dependency order: understand and profile the app; provision environments; automate safe release and monitoring; prove recovery/security/data flow; freeze and hand over. Architecture v1.7 is the revised design baseline, not an as-built diagram. Local Compose and the initial Databricks test are the verified baseline (user-reported).

## 2. Milestone schedule

| Working period | Epic / outcome | Exit evidence |
|---|---|---|
| Dec 1–4 | W1 · Plan the engagement and run the application locally (#658901) | Local app proof, BRD/WBS/plan/spec v1, Redmine plan, Databricks account and tested path |
| Dec 7–11 | W2 · Build and deploy DEV and PROD | IaC, Kubernetes workloads, resource tags and names, rebuild proof, capacity results |
| Dec 14–18 (Dec 16 holiday) | W3 · Automate safe releases and make health visible | Same-digest service release, approved promotion, zero-downtime rollback test, health/alert/SLO evidence |
| Dec 21–24 | W4 · Checkpoint 4 readiness | Restore/drill report, least privilege tests, daily dashboard/rerun/rebuild, costs, final docs |
| Dec 28 | W4 · Feature freeze | Only fixes, docs and cleanup allowed |
| Dec 29 | W4 · Final freeze | Final release tag, release declaration and <=8 slides |
| Dec 30 | W4 · Presentation and project closure | Live demo, destroy, cleanup proof, reflection, final time entries |

No work on Saturdays/Sundays (Dec 5–6, 12–13, 19–20, 26–27) or Dec 16 and 25. Stop servers before holidays and weekends. Automate working-day start/stop. Use four Epics only. W4 covers Dec 21–24 (32 h, CP4 readiness) and Dec 28–30 (24 h, finalization and handover), for 56 h in total. W4 ends on Dec 30, but CP4 deliverables are still due Dec 24. Never duplicate closure tasks. The [WBS](04_WBS.md) and [monthly Redmine plan](08_Redmine_Monthly_Plan.md) cover 20 working days and 160 planned hours (8 h/day).

[#660752](https://redmine.bjitgroup.com/issues/660752) covers isolated backup restoration. [#660753](https://redmine.bjitgroup.com/issues/660753) covers recovery of one stateless application pod, with measured recovery duration, sampled application impact and observed data consistency. The two tasks cover MH06.

[#660754](https://redmine.bjitgroup.com/issues/660754) covers MH07 under Story #660751. [#663647](https://redmine.bjitgroup.com/issues/663647) covers MH02 and MH10 with configuration validation, image provenance, Week 2 evidence and the rebuild runbook. Its estimate remains 2 h for Dec 21–23. The instructor-requested timed rebuild remains outstanding and the alternative is pending lead approval.

## 3. Current status and immediate plan

Day 1–2: 16 h estimated; 16 h 30 min spent as displayed on Epic #658901. Selection #658905 Resolved; repository #658911 Submitted; guideline analysis #659106, BRD #659108 and Project Plan #659110 Submitted. Preserve existing review statuses. Individual historical dates/hours and subsequent actual hours are unverified.

Day 4 status: application development and five multi-stage non-root Dockerfiles completed; eight Compose containers healthy; two concurrent workflows passed. Memory baseline is 605.5 MiB (about 606 MiB) idle. AWS access and Databricks account available. Direct PostgreSQL → JSONL → volume → SQL test passed: one loan, one borrow, one return. S3 was intentionally deferred pending provisioning approval; defined Databricks job and repeatable exporter remain open. Revised BRD, WBS, plan, technical specification, ADRs and Wiki are prepared for review, not submitted or approved by this revision.

Day 4 planned effort: 5 h data work; 3 h document finalization, Redmine evidence and checkpoint review. Record the lead's actual CP1 result. If the full path cannot be completed today, report the missing S3/job proof and replan with the lead. Reserve an initial recovery window on Dec 7; pass the earlier checkpoint before CP2.

## 4. Dependencies and acceptance gates

- Reuse the verified Dockerfiles and Compose baseline; verify service routes, migrations, data ownership and exact ECR mapping before Kubernetes manifests. Do not schedule completed Dockerization again.
- Assigned region/CIDR and IAM permission confirmation precede Terraform apply. Bootstrap must wait for SSM/K3s readiness before deployment.
- Finish the full Week 1 data path; start production daily runs by Dec 21 so several automatic runs can be shown by Dec 24. Implement/validate quality checks and dashboard early enough for evidence.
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
| Databricks quota / upload failure | Direct upload passed; complete S3/job path with approval, use small incremental batches, retry and alert, preserve raw file |
| Backup or shutdown interrupts data processing | Backup/export before shutdown, verify success, catch up failed dates; ensure weekends/holidays do not silently lose data |
| Single node lost | Rebuild and restore from off-node backup, measure RTO/RPO; no HA claim |
| Deadline or evidence gap | Report early in Redmine, replan dependencies, prioritize required proof |

## 6. Cost and acceptance approach

No actual AWS cost or assigned budget has been supplied. Record current spend and monthly estimate using the assigned region and working-hour schedule; include EC2, storage, public IPv4, ECR, S3, logs/metrics and any permitted job usage. Verify cost at least twice weekly and preserve cleanup proof. No paid external services.

## 7. Governance and reporting

Keep one private repository and four Epics aligned to the four checkpoints, with finalization and handover included in W4; Stories describe outcomes, Tasks <=8 h. Start of day plan, at most 1–2 active tasks, end-of-day actual/AI time, % done, evidence and commit links. Weekly Wiki is concise Done/Next/Blockers; checkpoint evidence pages link to tests, documents and pipelines. Reconcile Epic #658901 due Dec 2 and displayed 100% with outstanding work; do not overwrite trainer review statuses. Use ADRs for important choices. All projected hours/costs are estimates until recorded; inspect Cost Explorer twice weekly, report current and estimated monthly costs and destroy everything at handover.

**Sources:** H §§2,5–8; R §§2–8; A §5; D §§1–6; T §§1–6; M and V.
