# Guidelines and documentation analysis

**Project:** LibraFlow | **Engineer:** Talha Hossain SIfat | **Trainee ID:** 30260  
**Revision:** 04 December 2026 | **Timezone:** Asia/Dhaka | **Status:** Revised for review; lead approval pending.  
**Redmine:** #659106 (previous submission recorded; revised draft not submitted)

## 1. Engagement interpretation

The client has an existing application and requires a production-ready platform, not additional product features. The engineer must plan, build, operate, secure and hand over the platform independently. The final handbook permits justified tool choices but fixes the outcomes, delivery discipline and AWS restrictions.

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
- Build resources only through infrastructure code. Names use `trainee-30260-libraflow-<type>-<role>[-<nn>]`, lowercase, under 63 characters; follow service-specific exceptions for parameter/log paths.
- Mandatory tags: Name, Owner=`trainee-30260`, Project=`libraflow`, Environment=`prod` **even for shared AWS ECR**, CostCenter=`bjit-academy-ysd6-devops-cloud-final-project`.
- All created roles require `BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY`. Use MFA and protect access keys. Never touch other trainees' resources.
- Use Session Manager instead of public SSH and Parameter Store for secrets. Run Command and Cloud-init are selected implementation choices, not prescribed requirements.
- Automate daily shutdown and next-working-day startup; check Cost Explorer at least twice weekly; keep logs seven days; scale down before weekends/holidays; destroy resources at handover.

## 4. Data engineering rules

Databricks Free Edition is required by the dedicated data guideline. The platform must export new/changed records, preserve original date-partitioned S3 files and push the same file to a Unity Catalog volume with Files API. Databricks must not pull from S3. Define jobs, tables and dashboard as code and deploy via CLI. Run the export during working hours before shutdown; run the Databricks job only after the upload is confirmed; limit compute to daily data and avoid exceeding quotas. Keep the workspace private, mask PII before silver, and restrict the export identity to its raw bucket and token (plus required narrowly scoped permissions). Validate the full path at Checkpoint 1. On Dec 4 the direct PostgreSQL → JSONL → Databricks volume → SQL test passed (user-reported). Private S3 retention, a repeatable exporter and a defined processing job are still pending; do not treat the full path as passed.

## 5. Documentation and working standards

Use one private monorepo; first commit app code only (verify); trace commits to Redmine, never rewrite pushed history. One Epic per official checkpoint week (four Epics); include finalization and handover under W4. Stories under Epics, Tasks under Stories, each <=8 h. Daily updates include actual task time, AI Contributed Hour, blockers and evidence. Commit messages reference the real issue ID (e.g. `refs #659106`). Keep one or two active Tasks; close only after evidence, respecting trainer review states. Maintain the selected weekly Wiki format (Done / Next / Blockers) plus checkpoint evidence links; it does not replace daily ticket updates. Never report planned work as completed. Maintain short ADRs explaining alternatives and consequences.

## 6. Deliverables

Checkpoint 1 (Dec 4): BRD, WBS, Project Plan, Technical Specification v1, local execution, Redmine plan and Databricks account/path test. Checkpoints 2–4: progressively demonstrate must-haves. Final freeze Dec 29: final release tag, declaration and up to eight slides; handover Dec 30: live proof, destruction, cleanup evidence and reflection. Feature freeze Dec 28 permits only fixes, documents and cleanup. Dec 16/25 and weekends are non-working. See the [monthly Redmine plan](08_Redmine_Monthly_Plan.md).

## 7. Application eligibility and remaining checks

The local inventory is now known: frontend, User, Book, Loan and Notification services, PostgreSQL, MongoDB and RabbitMQ. Local workflows passed and Node.js/Python are reported; Loan Service PostgreSQL ownership is confirmed. Verify the other service data ownership, direct calls, versions, and first-commit integrity from the repository before claiming every eligibility item.

The previous mini-project PDFs were requested but could not be located in the accessible project or Library. The current final-project guidelines are authoritative; this package retains the existing concise headings, tables and weekly Wiki style without claiming exact mini-project compliance.

**References:** H §§1,3–7,10; A §§1–5; D §§1–6; R §§1–8; T §§1–6 (see [source register](README.md)).
