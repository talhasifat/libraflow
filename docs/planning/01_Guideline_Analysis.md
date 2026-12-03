# Guidelines and documentation analysis

**Project:** LibraFlow · **Date:** 03 December 2026 · **Revision:** Week 1 update\
**Redmine:** #659106 (previous submission recorded; revised draft not submitted)

## 1. Engagement interpretation

The client has an existing application and requires a production-ready platform, not additional product features. The engineer must plan, build, operate, secure and hand over the platform independently. The final handbook permits justified tool choices but fixes the outcomes, delivery discipline and AWS restrictions.

LibraFlow is a library management application. The [Technical Specification](05_Technical_Specification_v1.md#2-application-inventory) records its four backend services, frontend and data dependencies. The [BRD](02_BRD.md) records the Day 2 local run reported by the user.

## 2. Mandatory requirements and proposed implementation

| ID | Official requirement | LibraFlow design / evidence | Checkpoint |
|---|---|---|---|
| MH01 | DEV on local VM, PROD on AWS | Vagrant/VirtualBox DEV; EC2 PROD; live demonstration | 2 |
| MH02 | Rebuild from code | Terraform, Vagrant, Cloud-init/Bash, versioned manifests and Jenkins configuration; rebuild test | 2 |
| MH03 | All services in containers on Kubernetes | K3s in both environments; workload and service inventory | 2 |
| MH04 | Safe automated releases, approval only, same build, rollback without downtime | Jenkins, Trivy, immutable per-service ECR digest, DEV tests, SSM deployment, two PROD stateless replicas; continuous request evidence | 3 |
| MH05 | Service health, alerts and measurable service level | CloudWatch, Fluent Bit, health probes, SNS; measured SLI and triggered alert | 3 |
| MH06 | Backups, proven restore and failure recovery | Scheduled off-node S3 backups, restore drills, measured RTO/RPO | 4 |
| MH07 | Least access, protected secrets, minimal exposure | SG, NetworkPolicies, RBAC, SSM, encrypted storage, job-specific roles; access tests | 4 |
| MH08 | Daily trusted report, safe rerun, retained raw data | Incremental export to private S3, Files API push to Databricks, quality checks, Delta MERGE, dashboard and email | 4; path test at 1 |
| MH09 | Known and low cost | One permitted EC2, automated stop/start, retention, cost reviews and cleanup | 4 |
| MH10 | Transferable operating knowledge | Runbook, recovery plan/test report, cost report, final tech spec and ADRs | 4 |

## 3. Fixed AWS rules

- One assigned region and network range; one t3a.medium with gp3 up to 30 GB. No NAT gateway, Elastic IP or AWS load balancer.
- Build resources only through infrastructure code. Names use `trainee-<id>-<project>-<type>-<role>[-<nn>]`, lowercase, under 63 characters; follow service-specific exceptions for parameter/log paths.
- Mandatory tags: Name, Owner=`trainee-<id>`, Project=`libraflow` (confirm approved name), Environment=`prod` **even for shared AWS ECR**, CostCenter=`bjit-academy-ysd6-devops-cloud-final-project`.
- All created roles require `BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY`. Use MFA and protect access keys. Never touch other trainees' resources.
- Use Session Manager instead of public SSH and Parameter Store for secrets. Run Command and Cloud-init are selected implementation choices, not prescribed requirements.
- Automate daily shutdown and next-working-day startup; check Cost Explorer at least twice weekly; keep logs seven days; scale down before weekends/holidays; destroy resources at handover.

## 4. Data engineering rules

Databricks Free Edition is required by the dedicated data guideline. The platform must export new/changed records, preserve original date-partitioned S3 files and push the same file to a Unity Catalog volume with Files API. Databricks must not pull from S3. Define jobs, tables and dashboard as code and deploy via CLI. Run after upload, before/around the platform shutdown schedule; limit compute to daily data and avoid exceeding quotas. Keep the workspace private, mask PII before silver, and restrict the export identity to its raw bucket and token (plus required narrowly scoped permissions). Validate the full path at Checkpoint 1.

## 5. Documentation and working standards

Use one private monorepo; first commit app code only (verify); trace commits to Redmine, never rewrite pushed history. One Epic per week, Stories under Epics, Tasks under Stories, each <=8 h. Daily updates include actual time, AI contribution, blockers and evidence. Maintain the selected weekly Wiki format (Done / Next / Blockers) plus checkpoint evidence links; it does not replace daily ticket updates. Never report planned work as completed. Maintain short ADRs explaining alternatives and consequences.

## 6. Deliverables

Checkpoint 1: BRD, WBS, Project Plan, Technical Specification v1, local execution, Redmine plan and Databricks account/path test. Checkpoints 2–4: progressively demonstrate must-haves. Final freeze: release declaration and up to eight slides; handover: live proof, destruction, cleanup evidence and reflection.

**References:** H §§1,3–7,10; A §§1–5; D §§1–6; R §§1–8; T §§1–6 (see [source register](README.md)).
