# LibraFlow — Master Project Context

Last updated: 2026-12-03 | Week 1, Day 3
Status: Day 2 documents and Redmine references reconciled with the Architecture v1.6 planning drafts. Deployment, revised submissions and approvals remain unverified.

## 1. Project overview
- Project: LibraFlow
- Program: BJIT Academy YSD Batch 6 — DevOps & Cloud Engineering
- Engagement: Production Systems Engineering
- Kickoff: 1 December 2026
- Final presentation: 30 December 2026
- Application category: Library Management (assumed from project name; confirm)
- Repository URL, trainee ID, assigned AWS region and budget: TBD

## 2. Confirmed progress (user-reported)
- [x] Application development
- [x] Private GitHub repository setup
- [x] Engineering lead added as collaborator
- [x] Redmine project setup
- [x] Application selection approval
- [ ] Local end-to-end application execution verified
- [x] BRD — Redmine #659108 Submitted; local Day 2 draft reconciled
- [ ] WBS — Day 2 companion and Week 1 revision available; Redmine coverage pending
- [x] Project Plan — Redmine #659110 Submitted; local Day 2 draft reconciled
- [ ] Technical Specification v1 — draft available for review
- [ ] Redmine weekly plan verified
- [ ] Databricks account and full data path tested

Unchecked items are unverified or pending, not necessarily incomplete. Checked documentation items mean reported/submitted, not independently validated or accepted.

### Redmine evidence supplied on Day 3 (Days 1–2 progress)
- Epic #658901 — W1 · Plan the engagement and run the application locally: New, High, 100% Done, start Dec 1, due Dec 2; 16 h estimated, 16 h 30 min spent; 7 descendants open, 0 closed; epic AI Contributed Hour displays 0.00 (task-level values not verified).
- Story #658904 — LibraFlow project initialized: New. Task #658905 Select and register the application: Resolved; task #658911 Initialize the private GitHub repository: Submitted.
- Story #659105 — Project requirements and plan documented: New. Tasks #659106 Analyze project guidelines and documentation standards, #659108 Prepare Business Requirements Document, #659110 Prepare Project Plan: all Submitted.
- Review Epic due date against Dec 4 checkpoint, remaining tasks, percentage and status consistency. Do not close tickets without evidence or override trainer-specific submission workflow.
- The local Day 2 WBS is a separate companion document for #659110. Verify Redmine coverage before adding tasks.

## 3. Authoritative references
- YSD6_DevOps_Final_Project_Handbook.pdf
- YSD6_DevOps_Final_Project_Redmine_Guideline.pdf
- YSD6_DevOps_Final_Project_AWS_Guideline.pdf
- YSD6_DevOps_Final_Project_Data_Engineering_Guideline.pdf
- YSD6_DevOps_Final_Project_Deliverables_and_Timeline.pdf
- Previous mini-project handbook: not yet supplied; use as a style and quality reference only.

Current final-project guidelines take precedence. Do not treat this summary as a replacement for the source documents.

## 4. Milestones
| Date | Milestone |
|---|---|
| Dec 4 | Checkpoint 1: local app, BRD, WBS, Project Plan, Technical Specification v1, Redmine plan, Databricks account and tested data path |
| Dec 11 | Checkpoint 2: DEV and PROD built from code; Kubernetes; correct AWS tags and naming |
| Dec 18 | Checkpoint 3: safe automated releases, rollback without downtime, monitoring, alerts and measurable service level |
| Dec 24 | Checkpoint 4: recovery, backups, security, data flow, costs and final operational documents |
| Dec 28 | Feature freeze |
| Dec 29 | Final freeze; release declaration and slides |
| Dec 30 | Presentation, AWS destruction, cleanup proof and reflection |

## 5. Mandatory requirements
1. Local VM DEV and AWS PROD.
2. Reproducible environments built from code.
3. All services containerized on Kubernetes in both environments.
4. Automated tested and security-checked releases, same build promoted from DEV, approval only manual step, rollback without downtime.
5. Health of every service visible, alerts and measured service level.
6. Backups, proven restore, failure rehearsal, RTO and RPO.
7. Secrets protected, least privilege, minimal public exposure.
8. Automated daily business report, validation, alerts, idempotent reruns and retained raw data.
9. Known and minimized costs.
10. Clear rebuild and operations documentation.

Application requirements: at least four business services plus frontend, service-owned data, two storage technologies, direct communication, background processing and multiple programming languages.

## 6. Engineering constraints
- AWS: one region, one t3a.medium, gp3 up to 30 GB; no NAT gateway, Elastic IP or load balancer.
- AWS resources created from code, with required Name, Owner, Project, Environment and CostCenter tags and naming prefix. Required IAM boundary for created roles.
- Stop server each working day; check costs twice weekly; seven-day log retention; destroy resources at handover.
- Redmine: one Epic per week; Story under Epic; Task under Story, maximum eight hours each. Keep one or two tasks in progress. Daily evidence, actual time and AI Contributed Hour reporting; report blockers early.
- Git: private repository, ticket references in commits, no rewritten pushed history, no secrets. First commit application code only (verify separately).
- Databricks Free Edition: incremental export, raw S3 retention, push to Unity Catalog volume, bronze/silver/gold, quality checks, dashboard and failure email. Date-based safe reruns and rebuilds. Test full path in Week 1.
- Decisions require problem, options, decision, rationale and consequences.

## 7. Actual architecture and technology stack
**Application in source:** The React/Vite frontend calls four services. User and Book use Node.js and Express. Loan and Notification use Python and FastAPI. User and Loan each use a PostgreSQL database, and Book and Notification each use a MongoDB database. Loan publishes lifecycle events to RabbitMQ for Notification. See the [application inventory](05_Technical_Specification_v1.md#2-application-inventory) for the source references and local defaults.

**Proposed design (v1.6):** Vagrant/VirtualBox Ubuntu DEV, Terraform and Cloud-init/Bash first boot for PROD, and K3s and Kustomize in both environments. PROD uses one t3a.medium with encrypted gp3 up to 30 GB, a custom VPC with public subnet and internet gateway, dynamic IPv4, a restricted security group, Traefik and ClusterIP. SSM handles administration, deployments and secrets. Jenkins polls source control, tests and scans affected services, and promotes the DEV-tested digest from shared per-service ECR repositories after approval. The design uses two PROD stateless replicas where concurrency is safe, one DEV replica and one replica per stateful workload. It includes CloudWatch/SNS, seven-day log retention, S3 backups, automated stop/start and the required Databricks push pipeline. [Editable Architecture v1.6 XML](../architecture/LibraFlow_Architecture_v1.6.xml)

**Validation:** profile per-pod startup/idle/peak/load and system/jobs/surge, compare requested resources with allocatable and observed peak with usable capacity; continuous traffic release/rollback. Two replicas on one EC2 are not node-level HA. RPO <=6 h/RTO <=30 min are design targets only. No confirmed implementation, measured performance or successful test inferred from diagram.

## 8. Decision log
| Date | Decision | Rationale | Status / ADR link |
|---|---|---|---|
| 2026-12-03 | Per-service ECR shared DEV/PROD; immutable digest | Independent versioning and same build without copy | Proposed ADR 006 |
| 2026-12-03 | Custom VPC/public subnet, IGW/route, restricted SG | One-node AWS constraint, no EIP/NAT/LB | Proposed ADR 003 |
| 2026-12-03 | Cloud-init initial bootstrap; SSM operations/secrets | Rebuild from code, secure administration; no separate Cloud-init fee | Proposed ADR 002/004 |
| 2026-12-03 | Two PROD stateless replicas; empirical resource sizing | User-selected redundancy; reserve surge headroom and verify zero downtime | Selected design ADR 008/009; testing pending |
| 2026-12-03 | Mandatory Databricks and retained S3 raw | Official data engineering guideline | Proposed ADR 013 |
| 2026-12-03 | Weekly Wiki Done/Next/Blockers; daily task updates | User-selected concise reporting | Selected workflow ADR 015 |

## 9. Documentation standards
Guideline analysis task #659106 is Submitted. The local Day 2 analysis was reconciled with the [updated guidelines draft](01_Guideline_Analysis.md). Review the previous mini-project handbook for formatting guidance if it becomes available.

## 10. Current priorities
- Day 3 local run: use the source-based inventory to verify application execution and collect workflow evidence. The Day 2 report records librarian login, eight demo books and four ready backend services. [BRD](02_BRD.md)
- Review the reconciled BRD, Project Plan, WBS and Technical Specification v1, and confirm WBS coverage in Redmine.
- Start Databricks account and full data path test early: export → raw S3 → Unity Catalog volume → Databricks job. Use only permitted AWS resources from code; report any access blocker early.
- Complete/verify four-week Redmine plan and prepare Checkpoint 1 evidence page; update actual time, AI contribution, status and commit links; stop any running AWS server at end of day.

- User mentioned frontend/backend ECR repositories; context suggests previous project but environment and provisioning evidence not confirmed. Do not mark LibraFlow ECR creation done without evidence.

## 11. Open questions and blockers
- Confirm the configured runtime settings and verify core workflows in a local run.
- Previous mini-project handbook not yet reviewed.
- No specific technical blocker reported by user. Access, actual local execution, Databricks full path and WBS coverage remain unverified. Redmine Epic #658901 due Dec 2 and 100% Done despite remaining unverified Week 1 deliverables; reconcile openly.

- Pending: job IAM credential isolation, AWS/SSM permissions, ECR authentication after restart, TLS trust/dynamic IP, capacity/worker safety, actual SLO/RTO/RPO and release/rollback verification. No new verified measurements or implementation evidence.

## 12. Change log
| Date | Update | Evidence |
|---|---|---|
| 2026-12-02 | Initial context baseline | User-reported kickoff progress and five official guidelines |
| 2026-12-03 | Recorded Day 2 ticket IDs, submission statuses, effort and Day 3 priorities | User-provided screenshot of Epic #658901 |
| 2026-12-03 | Reconciled the v1.6 drafts with Day 2 and recorded the source-based application inventory | Day 2 documents, repository source and editable v1.6 XML |

## 13. Instructions for future chats
Read this file and relevant official guidelines at the start of a task. Prefer verified facts to assumptions. Identify gaps explicitly. At the end of substantive work, produce a concise context update with changed facts, decisions, evidence, task status and blockers. Do not claim implementation or verification without evidence. Ask the user to replace the shared master file with the updated version when necessary. Never include credentials or tokens.
