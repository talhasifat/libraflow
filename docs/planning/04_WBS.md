# Work Breakdown Structure

Proposed task-level schedule for Redmine

**Version 1.0 | Week 1 · Day 2 | Companion to #659110 | For review**

Each row is a proposed Task (≤8 hours) under the named Story and weekly Epic. Use existing issues where present. Estimates are planning values, not actual time or time logs. Day 2 estimates are not redistributed because individual ticket estimates are unverified; the screenshot shows 8 hours total across the Story.

## W1 · Plan the engagement and run the application locally

| **Story / task** | **Date** | **Estimate** |
| --- | --- | --- |
| Kickoff — application, repository and Redmine setup (reported complete) | 1 Dec | Existing |
| Local baseline — capture service inventory and local evidence | 2–3 Dec | 1 h |
| Planning — analyze guidelines (#659106) | 2 Dec | Existing |
| Planning — prepare BRD (#659108) | 2 Dec | Existing |
| Planning — prepare plan and WBS (#659110) | 2 Dec | Existing |
| Planning — complete Technical Specification v1 and key ADRs | 3 Dec | 2.5 h |
| Data feasibility — create account, confirm AWS permissions and provision minimal raw path from code | 3 Dec | 2 h |
| Data feasibility — export, S3, volume and job test | 3 Dec | 2.5 h |
| Planning — finalize Redmine hierarchy and estimates | 4 Dec | 1 h |
| Checkpoint — evidence page, rehearsal and review | 4 Dec | 2 h |

## W2 · Platform live

| **Story / task** | **Date** | **Estimate** |
| --- | --- | --- |
| DEV — automate Ubuntu VM setup and install K3s | 7 Dec | 3 h |
| Containers — create and test Dockerfiles for application components | 7 Dec | 5 h |
| AWS — Terraform state, VPC, IAM, S3 and ECR | 8 Dec | 5 h |
| AWS — EC2, SSM and Bash bootstrap; validate access | 8 Dec | 3 h |
| Kubernetes — base manifests and dependency StatefulSets/PVCs | 9 Dec | 4 h |
| Kubernetes — Kustomize DEV and PROD; ingress and secrets | 9 Dec | 4 h |
| Platform — deploy both environments and test ECR refresh | 10 Dec | 4 h |
| Platform — capacity, TLS/access and rebuild tests | 10 Dec | 4 h |
| Checkpoint — verify all workloads, tags and evidence; CP2 | 11 Dec | 4 h |

## W3 · Safe changes and visible health

| **Story / task** | **Date** | **Estimate** |
| --- | --- | --- |
| Release — install/configure Jenkins from code; SCM and credentials | 14 Dec | 3 h |
| Release — change detection, tests, build, Trivy, DEV ECR | 14 Dec | 5 h |
| Release — DEV deploy, smoke test and record digest | 15 Dec | 3 h |
| Release — approval, copy to PROD ECR, SSM deploy and rollback | 15 Dec | 5 h |
| Observability — collect service health, metrics and logs | 17 Dec | 4 h |
| Observability — CloudWatch dashboard, SNS and shutdown-aware alerts | 17 Dec | 4 h |
| Checkpoint — test independent release, rollback, alert and SLO; CP3 | 18 Dec | 6 h |

## W4 · Ready for handover

| **Story / task** | **Date** | **Estimate** |
| --- | --- | --- |
| Recovery — database backup jobs, S3 and broker strategy | 21 Dec | 4 h |
| Recovery — restore/rebuild and measure RTO/RPO | 21 Dec | 4 h |
| Data — scheduled export, private raw S3 and volume upload | 22 Dec | 4 h |
| Data — Delta layers, checks, dashboard, notifications | 22 Dec | 4 h |
| Data — rerun, backfill and rebuild evidence | 23 Dec | 3 h |
| Security/cost — IAM, secrets, access, schedule and cost review | 23 Dec | 3 h |
| Handover — draft runbook, recovery report and cost report | 23 Dec | 2 h |
| Handover — final specification, ADRs and CP4 evidence | 24 Dec | 5 h |

## Final delivery · freeze and handover

| **Task** | **Date** | **Estimate** |
| --- | --- | --- |
| Feature freeze; fixes, documentation and cleanup only | 28 Dec | 6 h |
| Final freeze; release declaration, final tag and slides | 29 Dec | 6 h |
| Live presentation, AWS destroy, cleanup proof and reflection | 30 Dec | 6 h |

Use existing W4 Epic or a trainer-approved grouping for freeze/handover; do not silently add a fifth weekly Epic. Replan if Week 1 feasibility or capacity tests fail. Holidays: 16 and 25 Dec. Source: official Timeline pp.1–4 and Redmine Guideline pp.1–2.
