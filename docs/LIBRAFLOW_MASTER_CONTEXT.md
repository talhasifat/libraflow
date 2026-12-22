# LibraFlow — Master Project Context

Updated 2026-12-22 | Repository handover

Use the [current handover guide](660719-aws-foundation.md) for the revised operating hours, CP3 and backup caveats, deployment prerequisites and recovery procedures. Earlier entries record the configuration at the time of each exercise. Git changes alone do not update installed services.

## Week 4 recovery and security | #660751

**Database restore | #660752.** The Dec 21 isolated restore verified eight archive members and compared the five business datasets and library relationships. The measured drill took 17.12 s. The backup recovery point was 34m50s old at the live reference check, and no business changes were found within the measured scope. The drill excluded application startup and queued or in-flight message bodies. All temporary containers and their test volume were removed. [Recovery record](backup-recovery.md#december-21-isolated-database-restore--660752) · [Redmine evidence](https://redmine.bjitgroup.com/issues/660752)

**Workload recovery | #660753.** Kubernetes replaced one stateless Book Service pod in 10.98 s. The 103 node-local catalog samples included 102 successes and one HTTP 502. Fingerprints for 11 book and 17 loan records matched before and after. PROD remained on protected revision 37, with five services ready, four Bound claims and 17 OK alarms. These measurements cover a single workload and sampled node-local ingress. [Recovery record](backup-recovery.md#december-21-controlled-workload-recovery--660753) · [Measured evidence](https://redmine.bjitgroup.com/attachments/230810)

**Security and access | #660754.** IAM boundaries, workload identity, IMDS isolation, RBAC, NetworkPolicies and private Kubernetes API TLS were verified in scope. Office HTTP is limited to approved IPs and remains plaintext under the instructor certificate restriction. Trivy found no secrets in the four added image scans. PostgreSQL and MongoDB each had one critical package finding. The detailed review preserves the findings and verification limits. [Security report](security-verification.md) · [Scan evidence](https://redmine.bjitgroup.com/attachments/230824)

**Infrastructure reproducibility | #663647.** Vagrant validation, strict Helm lint and rendering with active DEV values, and five Terraform root validations passed on the pinned main source. The five running application images in DEV revision 23 and protected PROD revision 37 matched Jenkins Builds 38 or 40 and ECR source labels. Week 2 records verify the eight rebuilt DEV components, migrations and persisted loan across reboot. The 3m20s catalog and 3m59s readiness observations measure the reboot. Historical source mapping and the instructor-requested timed end-to-end rebuild remain incomplete, and lead approval of this alternative is pending. The runbook documents the still-unverified replacement and protected state recovery sequence. [Runbook](06-runbook.md#rebuild-from-code) · [Validation evidence](../evidence/663647/reproducibility-validation.json) · [Redmine](https://redmine.bjitgroup.com/issues/663647)

## Redmine-to-Git synchronization | December 18

The audit compared Redmine completion records, deployed implementations, local worktrees, and GitHub main at `60436f7`. The Jenkins delivery and HTTP browser fixes were already merged. Separate review branches now carry the missing Bronze/Silver notebook, workstation monitoring and CloudWatch source, scoped CI publisher and PROD bootstrap configuration, and sanitized evidence. The existing Gold commit `d0afbaf` is preserved on its now-published feature branch. Review #660736 before #660740, #660737 before #660744, and #660739 before reusing the #660743 observer. The report lists verified remote tips, tests, merge order and pending evidence. GitHub readback found that PR #29 merged Bronze/Silver and PR #32 merged both monitoring branches. The Gold source and remaining review branches are listed in the audit report. Checkpoint acceptance, the first scheduled four-task reporting run, named dashboard reviewer access and the workstation PROD tunnel are still open. #660748 stays In Progress and #660749 stays New. [Audit report](../evidence/checkpoint-03/redmine-git-sync-2026-12-18.md) · [Checkpoint evidence branch](https://github.com/talhasifat/libraflow/tree/docs/task-660747-checkpoint-3-evidence)

**Milestone 1 completed through DEV.** Main `ac76927` passed SCM-triggered Jenkins Build #13 with 162 tests, 25 security checks, six immutable publications and 15 DEV business checks. Helm revision 5 is the verified DEV target. Manifest SHA-256 `b89f50f6dd9ded7a9c12a931762b27d08cc57861ad3d45b6b0d924a552c821e9`.

**CD-07 is local.** The [manual approval gate](../jenkins/README.md#manual-prod-approval-cd-07) binds the owner-authorized human Jenkins ID `admin` to a single verified release of the five DEV applications. Loan Exporter is separate. The 55 focused tests and native syntax validation passed. Live input remains pending for the consolidated CD-07 through CD-09 integration. No PROD promotion occurred.

## CD-08 | Scoped access provisioned

**Verified December 15.** DEV plugin 1.2.896.0 passed signature, package and idempotence checks. The restricted guard, ServiceAccount, namespace RBAC and admission controls were provisioned. Temporary SSH access was tested and revoked. The corrected policy preserves the existing JWT Secret projections. Five current image dry runs passed and five foreign tags were denied. Helm upgrade and same-revision rollback previews passed. During a 675-second PROD access test Kubernetes rejected the expired first token and accepted the renewed one. Renewal is between steps. No single long-running Helm operation was exercised. All 72 focused offline tests passed. PROD remained at revision 6 with unchanged protected state.

**Authorization.** On December 17, 2026, the project owner confirmed BJIT instructor authorization to use the assigned trainee IAM credential in protected Jenkins Credentials for unattended PROD delivery through AWS-managed SSM port forwarding. The ECR publisher keeps its separate identity.

**Activation verified December 17.** Jenkins enrolled the three encrypted PROD credentials, installed the trust pins, and authenticated through both AWS-managed SSM tunnels. The forced command, release-signing key, renewable scoped tokens, RBAC and cleanup passed a non-deploying probe. Jenkins stayed at Build #13 and PROD at Helm revision 6. CD-09 and the consolidated pipeline run remain pending. [Activation and access rollback](prod-deployment.md).

## CD-09 | PROD verification and recovery

**CD-09 implementation prepared December 17.** The signed guard verifies all five PROD runtime digests against the approved DEV release. Automatic recovery uses the pinned previous known-good Helm revision, protects migrations and persistent resources, and verifies three health and digest samples before recording recovery. Short-lived tokens renew during Helm commands. Ambiguous writes and failed rollback retain the pending record. The 83 focused tests, native Jenkinsfile validation and read-only PROD dry runs passed. Live deployment and rollback remain pending. [Recovery runbook](prod-deployment.md#cd-09-recovery-and-integration).

**Milestone 2 review, December 17.** Jenkins quiet-down is active at Build #13. The matching protocol-2 guard was installed after a checksum-verified backup of the CD-08 worker. PROD revision 6, eight ready workloads and four Bound claims passed the protected baseline readback. Token renewal during a read-only watch and a scoped rollback preview passed. Keep Jenkins on hold through PR review. A separate approval is required for deployment.

**Operational checks replace the fixed PROD window.** Before dispatch, Jenkins verifies the assigned EC2 instance is running with healthy status checks and reads the next enabled shutdown from the live Scheduler calendar. The signed guard uses that deadline and checks for active or imminent Loan Exporter work from the live CronJob. It shares the backup collector’s lock during Helm writes and recovery and preserves the fresh backup, manual approval, strict Trivy, runtime digest and rollback requirements. Build #14 was cancelled during tests at the owner’s request. The fresh run requires the updated revision on main and the matching protocol-3 guard and collector.

**Manual approval identity.** Build #15 passed CI, publication and DEV business verification and stopped at the original `admin`-only gate. The owner designated `libraflow-ci-admin` to submit the manual decision for a fresh verified release. The Jenkins input, decision validation and protocol-4 guard all enforce that identity. Build #15 retains its blocked receipt.

### Historical snapshot | 2026-12-11 | Week 2, Checkpoint 2
Status: The operator reported completed capacity and rolling-replacement verification. The scheduled PROD exporter and the first manual off-node backup passed their engineering checks. Isolated application restore and measured RTO/RPO remain pending.

## 1. Project overview
- Project: LibraFlow
- Program: BJIT Academy YSD Batch 6 — DevOps & Cloud Engineering
- Engagement: Production Systems Engineering
- Kickoff: 1 December 2026
- Final presentation: 30 December 2026
- Application category: Library Management (user-confirmed)
- Engineer: Talha Hossain SIfat (user-provided spelling)
- Trainee ID: 30260
- Local repository: `D:\LibraFlow`
- Reporting timezone: Asia/Dhaka (UTC+06:00)
- Repository URL, assigned AWS region and budget: TBD

## 2. Confirmed progress (user-reported)
- [x] Application development
- [x] Private GitHub repository setup
- [x] Engineering lead added as collaborator
- [x] Redmine project setup
- [x] Application selection approval
- [x] Dockerization: five multi-stage application images, all running as non-root; root Compose stack with eight healthy containers.
- [x] Local application execution: two concurrent end-to-end workflows passed, covering registration, catalog, borrowing, inventory, returns and RabbitMQ notifications.
- [x] Borrow request replay fixed to return HTTP 200 for an existing loan (user-reported test result).
- [x] Local test data seeded and librarian access verified.
- [x] AWS access provided (CLI authentication, region and permissions not independently verified).
- [x] Databricks Free Edition account created.
- [x] Direct Databricks feasibility test: PostgreSQL export, JSONL upload, checksum match and SQL reconciliation passed.
- [ ] Repeatable date-parameterized exporter implemented and tested.
- [ ] Private S3 raw data retention provisioned from code and tested (deferred by user; AWS provisioning approval required).
- [ ] Databricks processing job executed and reconciled against source.
- [x] BRD draft revised; prior #659108 Submitted; revised submission/approval unconfirmed.
- [x] WBS draft revised; existing ticket coverage unconfirmed.
- [x] Project Plan draft revised; prior #659110 Submitted; revised submission/approval unconfirmed.
- [x] Technical Specification v1 draft revised with actual baseline and proposed v1.7 design.
- [x] Full monthly Redmine plan prepared as a draft; live issue creation/reconciliation unverified.
- [ ] Full Checkpoint 1 data path tested: export -> S3 -> volume -> job. Direct upload/SQL test is partial evidence only.
- [ ] Checkpoint 1 Redmine evidence page submitted and checkpoint accepted by engineering lead

Unchecked items are pending or unconfirmed, not necessarily incomplete. The older Day 2 screenshot showed prior submissions; these are not the same as accepted documents. Day 4 revised drafts are prepared, not submitted or approved by this review. User confirmed no Databricks work was done on Day 3; the initial direct-upload test was completed on Day 4. Implementation and test results are user-reported; raw logs, repository files and commit links have not been independently inspected in this chat.

### Redmine evidence supplied on Day 3 (Days 1–2 progress)
- Epic #658901 — W1 · Plan the engagement and run the application locally: New, High, 100% Done, start Dec 1, due Dec 2; 16 h estimated, 16 h 30 min spent; 7 descendants open, 0 closed; epic AI Contributed Hour displays 0.00 (task-level values not verified).
- Story #658904 — LibraFlow project initialized: New. Task #658905 Select and register the application: Resolved; task #658911 Initialize the private GitHub repository: Submitted.
- Story #659105 — Project requirements and plan documented: New. Tasks #659106 Analyze project guidelines and documentation standards, #659108 Prepare Business Requirements Document, #659110 Prepare Project Plan: all Submitted.
- Review Epic due date against Dec 4 checkpoint, remaining tasks, percentage and status consistency. Do not close tickets without evidence or override trainer-specific submission workflow.
- WBS may be included in the submitted Project Plan; inspect before creating duplicate work.

## 3. Authoritative references
- YSD6_DevOps_Final_Project_Handbook.pdf
- YSD6_DevOps_Final_Project_Redmine_Guideline.pdf
- YSD6_DevOps_Final_Project_AWS_Guideline.pdf
- YSD6_DevOps_Final_Project_Data_Engineering_Guideline.pdf
- YSD6_DevOps_Final_Project_Deliverables_and_Timeline.pdf
- Previous mini-project PDFs were requested; project/Library search returned no matching mini-project documents. Exact inherited formatting could not be verified. Use the current final-project rules and the existing concise document/Wiki style.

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

**Calendar:** 20 working days (Dec 1–4, 7–11, 14–15, 17–18, 21–24, 28–30). Saturdays/Sundays and Dec 16/25 are off. Proposed 160 h at 8 h/day; actual/AI hours remain separate. User confirmed exactly four Epics. W1: 32 h; W2: 40 h; W3: 32 h; W4: 56 h (32 h CP4 work Dec 21–24 + 24 h finalization/handover Dec 28–30). W4 due Dec 30; CP4 remains due Dec 24. Finalization and handover use W4-S5 and W4-S6. No fifth Epic; live issue reconciliation and lead review remain pending.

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
- AWS resources created from code, with required Name, Owner, Project, Environment and CostCenter tags and naming prefix. Required IAM boundary for created roles: `BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY`.
- AWS naming: mandatory trainee prefix `trainee-30260-`; project resource names begin `trainee-30260-libraflow-`. Required tags: Owner=`trainee-30260`, Project=`libraflow`, Environment=`prod`, CostCenter=`bjit-academy-ysd6-devops-cloud-final-project`, Name=resource-specific name. Names are planned unless creation is explicitly verified.
- Planned raw S3 bucket: `trainee-30260-libraflow-s3-data-raw`. Planned Databricks token parameter: `/trainee-30260/libraflow/databricks-token`. ECR naming: `trainee-30260-libraflow-ecr-<service>`; per-service mapping reported in the actual application repository README (not this documentation package README). Do not provision AWS resources without user approval.
- Stop server each working day; check costs twice weekly; seven-day log retention; destroy resources at handover.
- Redmine: four Epics aligned to the four official checkpoint weeks, with finalization and handover under W4; Story under Epic; Task under Story, maximum eight hours each. Keep one or two tasks in progress. Daily evidence, actual time and AI Contributed Hour reporting; report blockers early.
- Git: private repository, ticket references in commits, no rewritten pushed history, no secrets. First commit application code only (verify separately).
- Databricks Free Edition: incremental export, raw S3 retention, push to Unity Catalog volume, bronze/silver/gold, quality checks, dashboard and failure email. Date-based safe reruns and rebuilds. Test full path in Week 1.
- Decisions require problem, options, decision, rationale and consequences.

## 7. Actual architecture and technology stack
**Target design (v1.7; proposed, not as-built):** Preserve v1.6 decisions: Vagrant/VirtualBox Ubuntu DEV VM; Terraform + Cloud-init/Bash PROD; K3s/Kustomize both; one t3a.medium, encrypted gp3 ≤30 GB, custom VPC/public subnet/IGW/routes, dynamic IPv4 and restricted security group. Traefik/ClusterIP, SSM Session Manager/Run Command and Parameter Store, no public SSH/API/database ports. Local Jenkins Docker/JCasC polls GitHub, builds/tests/scans affected services, pushes immutable per-service ECR digest, verifies DEV and promotes same digest after approval; automatic rollback and continuous traffic proof pending. Two stateless PROD replicas; Notification worker one until concurrency proven, data workloads one each; rolling surge 1/unavailable 0. CloudWatch/Fluent Bit/SNS, 7-day logs, off-node S3 backups, scheduled working-day start/stop, Databricks push pipeline. SLO 99% successful availability and p95 <500 ms, RTO ≤30 min and RPO ≤6 h are proposed targets subject to lead agreement and measurement. Editable [architecture v1.7](architecture/LibraFlow_Architecture_v1.7.xml) retains original design with actual inventory/benchmark updates and separate data status page. Actual deployment not verified.

User-reported local component inventory: Frontend, User Service, Book Service, Loan Service, Notification Service, PostgreSQL, MongoDB and RabbitMQ (eight containers). Five multi-stage Dockerfiles; all five application containers run as non-root. Frontend and Node.js services use Alpine; Python services use Debian slim for pinned dependency compatibility. Loan Service is Python with PostgreSQL. Remaining service-specific languages, data ownership, communication details and infrastructure choices must be verified from the repository; do not invent them.

### 7.0 Local Compose implementation and verification
- Root `compose.yaml` runs the eight containers under Compose project `libraflow-compose` and applies Prisma and Alembic migrations.
- Fresh checkout: run `node scripts/configure-compose.mjs` once from repository root to generate Git-ignored configuration. Start from repository root with `docker compose up --build --wait`.
- Local frontend: `http://127.0.0.1:8080`.
- All eight containers passed health checks; two concurrent end-to-end workflows passed (registration, catalog, borrowing, inventory, returns, RabbitMQ notifications).
- Loan API was fixed so replaying a borrow request returns HTTP 200 for the existing loan.
- Benchmark containers and volumes were removed afterward (user-reported).
- Seeded eight sample books; separate librarian admin verified sign-in and admin endpoint access. Credentials are held in Git-ignored `.env.librarian`; do not copy or disclose their values.
- Member borrowed and returned The Atlas of Quiet Places on 2026-12-04 at 09:55:24 and 09:55:34 Asia/Dhaka respectively. Read-only PostgreSQL query confirmed 1 loan row, 1 borrow, 1 return and status `RETURNED`.
- Kubernetes DEV/PROD deployment remains a Checkpoint 2 deliverable; local Compose success is not evidence of Kubernetes deployment.

### 7.1 Local container resource baseline (reported 2026-12-04)
| Container | Idle RAM (MiB) | Workflow peak RAM (MiB) | Image size (MiB) |
|---|---:|---:|---:|
| Frontend | 7.5 | 9.1 | 8.2 |
| User Service | 30.6 | 33.1 | 150.3 |
| Book Service | 38.2 | 42.2 | 68.2 |
| Loan Service | 78.4 | 80.4 | 70.8 |
| Notification Service | 58.1 | 59.7 | 60.6 |
| PostgreSQL | 43.5 | 47.3 | 111.9 |
| MongoDB | 222.8 | 201.9 | 305.7 |
| RabbitMQ | 126.4 | 166.7 | 80.5 |
| Total (sum of per-container figures) | 605.5 | 640.4 | 856.2 |

- Idle RAM is the average of three samples after startup; aggregate idle RAM reported as approximately 606 MiB.
- Workflow peak is each container's highest sampled RAM during a short test of two concurrent borrow-and-return workflows. Both passed (user-reported).
- The sum of individual peaks is not a measured simultaneous system peak. MongoDB's sampled workflow peak is below its idle average; use the higher observation when establishing a conservative baseline, and re-test.
- MongoDB and RabbitMQ account for approximately 57.7% of idle container memory.
- Reference: https://docs.docker.com/reference/cli/docker/container/stats/ (user-supplied methodology reference, not independently checked).
- Evidence: user-reported table and workflow outcome in Week 1, Day 4 chat. Raw Docker stats outputs, test logs and CPU measurements have not been supplied or independently inspected.

### 7.2 Kubernetes resource-sizing constraint for Week 2
- User direction: use the local resource measurements to inform Kubernetes resource requests and limits; include PROD replicas in the capacity budget.
- Final CPU/memory requests and limits are TBD. The selected stateless PROD target is two replicas, subject to measured fit; notification worker starts at one until concurrency-safe. These short Docker measurements are a starting point, not production load-test evidence. Collect CPU metrics and longer workload tests, then validate in Kubernetes before fixing values.
- Budget for the maximum planned replicas, rolling-update overlap, Kubernetes system pods, OS, monitoring/logging and recovery headroom within the permitted single t3a.medium. Compare requested resources against node allocatable capacity and measured total usage against real capacity.
- Illustrative scenario only: two replicas of each of the five application components plus one of each of PostgreSQL, MongoDB and RabbitMQ (13 workload instances). Sum of idle observations: 818.3 MiB. Sum of sampled workflow maxima: 864.9 MiB. Sum using the higher of each idle/workflow observation: 885.8 MiB. One worker rather than two yields 826.1 MiB using higher observations; all five doubled plus one extra Loan pod during rollout yields 966.2 MiB before platform overhead. These are arithmetic estimates, not measured multi-replica loads or approved resource budgets.
- Validate whether application components support multiple replicas safely, including notification consumption, concurrency, session/state behavior and dependency load. Do not blindly replicate stateful components; evaluate persistence, backup and recovery separately.
- Avoid memory limits equal to a short measured peak. CPU usage and sustained load are not provided. Record OOM kills, CPU throttling, latency, and scheduling headroom during testing; adjust budgets based on evidence.
- Single-node PROD replicas may support pod-level recovery and rolling releases but do not establish node-level high availability. Do not claim otherwise.
- Record final sizing decisions and alternatives in an ADR; reflect validated values consistently in Technical Specification, Kubernetes manifests and checkpoint evidence.

### 7.3 Data engineering: verified source and direct Databricks test (2026-12-04)
- Source: Python Loan Service, PostgreSQL `loans_db.public.loans`, internal Compose address `postgres:5432`. Schema in `services/loan-service/app/database.py` and initial Alembic migration.
- Extraction strategy: select new/changed rows using `updated_at`; calculate business counts using `borrowed_at` and `returned_at`. A borrow and a return are recorded on the same loan row, not two distinct loan rows. Test date was 2026-12-04 in Asia/Dhaka; date-window and timezone handling for production remain to be implemented and tested.
- User explicitly requested direct Databricks upload first, deferring the S3 step. Tested path: local PostgreSQL -> local JSONL -> Databricks CLI upload -> Unity Catalog managed volume -> Databricks SQL. PostgreSQL remained within the Docker network. Export used a read-only SQL query and included loan and book fields.
- Databricks CLI v1.30.0 at `.cache\libraflow-databricks\cli\databricks.exe` (Windows, user-reported). Browser OAuth configured local profile `libraflow` for workspace `https://dbc-c1a34bef-fdf6.cloud.databricks.com/`. No token values or credentials are included here.
- Managed volume: `workspace.default.libraflow_checkpoint1`.
- Uploaded file: `/Volumes/workspace/default/libraflow_checkpoint1/loans/date=2026-12-04/loans-f1680d7bbd71.jsonl`.
- Downloaded file matched local SHA-256 checksum; digest itself not supplied. SQL reconciliation: 1 loan row, 1 borrow, 1 return, 1 RETURNED status. Evidence SQL statement ID: `01f1ef98-c3be-1b08-b26c-f36e7e1903c0`.
- This was a manual one-time test, not a repeatable exporter, automated job, S3 test or complete production pipeline. Do not claim the official Week 1 full path is verified.

### 7.4 Target data engineering architecture and remaining work
- Required path: extract new and changed records once; preserve the original file in private S3; push the same file to the Databricks Unity Catalog volume from the export job; process in a Databricks job. Databricks Free Edition must not pull from S3 directly.
- Next: implement/test repeatable date-parameterized exporter; after explicit user approval provision private raw S3 bucket via IaC and store the export; push the same file to the volume; run a Databricks processing job and reconcile output with source. Attach evidence of each step to Redmine.
- Proposed tooling (not final implementation): lightweight Python exporter, Boto3, Databricks Files API, Databricks CLI deployments, Kubernetes CronJob for future PROD schedule, Parameter Store for token. Any S3-based retry/replay must use an explicitly authorized external job; no Databricks direct S3 read. Separate least-privilege write-only normal export access from any approved recovery read access.
- Checkpoint 4: daily scheduling before server shutdown; bronze/silver/gold Delta tables; field/type/duplicate/value/totals checks, privacy masking before silver, safe MERGE reruns, backfills, rebuild from retained raw, dashboard and failure notifications. Jobs, tables and dashboard defined as code. Keep workload lightweight on the single EC2; perform analytics in Databricks.
- Proposed metrics: daily borrows and returns, active/overdue loans and popular books, subject to actual schema and business semantics. No final dashboard implemented or measured.
- Evidence to attach: Docker health checks and workflow results, memory measurements, source SQL counts, volume/file path, matching checksum result, Databricks SQL statement ID and later S3/job results. Do not expose credentials or private customer data.

## 8. Decision log

See [ADRs 001–020](06_Decision_Records.md) for original Dec 3 choices and Dec 4 refinements. Key prior decisions include Vagrant/Terraform/Cloud-init, K3s/Kustomize, SSM, per-service shared ECR, Jenkins, two stateless PROD replicas and weekly Wiki.

| Date | Decision | Rationale | Status / ADR link |
|---|---|---|---|
| 2026-12-04 | Base Kubernetes resource sizing on measured local consumption and include PROD replicas in capacity planning | Respect the single-server AWS constraint and avoid arbitrary resource allocations | User-directed constraint; numeric requests/limits and replica safety TBD; ADR 008/009 |
| 2026-12-04 | Test direct Databricks upload before S3 | User-directed feasibility test sequence; validate connectivity and file integrity first | Direct test passed; S3 deferred pending user approval; full Checkpoint 1 path remains incomplete; ADR 017 |
| 2026-12-04 | Use Loan Service PostgreSQL records as initial analytics source | Actual schema inspected; updated_at supports changed-record extraction and borrow/return timestamps support counts | Source and one-row test verified by user report; repeatable exporter pending; ADR 018 |
| 2026-12-04 | Use multi-stage, non-root application containers; Alpine for frontend/Node.js and Debian slim for Python | Python base selected for pinned dependency compatibility; other rationale to be documented | Implemented and tested locally per user; ADR 016 |

## 9. Documentation standards
Current documents use short numbered sections, requirements/evidence tables, WBS, decision records and weekly Done/Next/Blockers. Prior mini-project PDFs could not be retrieved. Exact format compliance remains unverified; official final-project guidelines take precedence.

## 10. Current priorities
- Attach verified local execution, resource measurements and data-path partial evidence to Redmine.
- Review and submit revised BRD, WBS, Project Plan and Technical Specification v1; revised files are prepared, submission/lead acceptance pending.
- Reconcile and enter the [monthly Redmine plan](08_Redmine_Monthly_Plan.md); the [Checkpoint 1 evidence page](09_Checkpoint1_Evidence.md) is prepared but not posted. Report any incomplete checkpoint requirement honestly, with next action; acceptance status is unknown.
- Complete the repeatable date-parameterized exporter; obtain user approval for S3 IaC provisioning; retain raw data in S3, push the same file to the volume, run a Databricks processing job and reconcile output.
- Proposed Day 4 Story: Finalize project planning and validate data engineering readiness for Checkpoint 1. Proposed 5 h data work (direct test 2 h, full S3/job 3 h) and 3 h documents/evidence/checkpoint (2 h + 1 h); use existing tickets instead of duplicating. Historical per-day allocations are proposed, not backdated actuals. Actual ticket creation, task closure and time logs unverified. Do not close the full data-path task on the basis of the partial upload test.
- Week 2: validate Kubernetes requests/limits and PROD replicas against the local baseline and AWS constraints.

## 11. Open questions and blockers
- S3 provisioning deliberately deferred by user; explicit approval required before creation. This is an outstanding dependency, not a reported AWS failure.
- Repeatable exporter and Databricks processing job not yet completed/tested. Full Checkpoint 1 path is outstanding.
- AWS region, budget, CLI authentication and permissions not confirmed; repository URL and new ticket IDs not provided; known historical IDs preserved above.
- Revised documentation and monthly plan are prepared; Redmine submission, lead acceptance and current actual/AI time logs not reported.
- Remaining service-specific architecture details, code/commit evidence, CPU baseline, sustained load, Kubernetes overhead and safe replicas require verification.
- Previous mini-project PDFs not accessible for exact formatting review. No other specific technical blocker reported.

- Open design gates: TLS trust/dynamic IP, SSM/IAM permission checks and workload credential isolation, ECR pull refresh, worker concurrency, CPU/K3s headroom, agreed service hours and SLO/RTO/RPO, code-only rebuild, recovery and release tests. If CP1 remains incomplete, record lead feedback today and complete before CP2; Dec 7 contingency proposed. No AWS resources were created by this documentation review.

## 12. Change log
| Date | Update | Evidence |
|---|---|---|
| 2026-12-02 | Initial context baseline | User-reported kickoff progress and five official guidelines |
| 2026-12-03 | Reconciled prior Day 1–2 Redmine screenshot and proposed architecture v1.6 | Uploaded Day 3 master context and documents; 16 h estimate / 16.5 h actual aggregate |
| 2026-12-04 | Day 4 planning: Databricks carried forward; document finalization and initial data-path test planned | User message and proposed Redmine tickets |
| 2026-12-04 | Local container inventory, memory/image baseline, successful concurrent borrow-and-return workflows; resource sizing and PROD replica planning constraint | User-reported measurement table and methodology; raw evidence pending |
| 2026-12-04 | Confirmed engineer name, trainee ID 30260, project naming, local repository and reporting timezone | User messages |
| 2026-12-04 | Dockerization completed; health checks, concurrent workflows, replay fix, seed/admin tests, verified borrow/return activity | User-reported implementation and test summary |
| 2026-12-04 | AWS access and Databricks account available; confirmed PostgreSQL source; direct JSONL upload and SQL reconciliation passed; S3 deferred and job pending | User-reported source counts, volume file path, checksum match and SQL statement ID |

| 2026-12-04 | Reviewed all ten uploaded artifacts; reconciled master, BRD, WBS, Project Plan, Technical Specification, ADRs and Wiki; added full Redmine plan, evidence page and v1.7 diagram | Revised package; automated date/hour/link/XML checks; raw runtime proof and lead approval remain pending |

| 2026-12-04 | Corrected planning hierarchy to four Epics at user direction; moved finalization and handover into W4-S5/S6; dates, task descriptions and estimates retained | Revised WBS, Redmine plan, Project Plan, ADR 020, README and review report; live Redmine unchanged |

## 13. Instructions for future chats
Read this file and relevant official guidelines at the start of a task. Prefer verified facts to assumptions. Identify gaps explicitly. At the end of substantive work, produce a concise context update with changed facts, decisions, evidence, task status and blockers. Do not claim implementation or verification without evidence. Ask the user to replace the shared master file with the updated version when necessary. Never include credentials or tokens.

## Checkpoint 2 ? Story #660725

- GitHub [PR #9](https://github.com/talhasifat/libraflow/pull/9) merged the prior PROD deployment branch. The Week 2 changes build on [main at 8cfa88d](https://github.com/talhasifat/libraflow/commit/8cfa88d77f497bac862c00e37a9f4131c75b61f6), including the existing planning and architecture folders.
- Task #660726. The operator reported completed Kubernetes capacity and rolling-replacement verification.
- Task #660727. The first automatic PROD export of December 10 completed December 11 at 10:30:49 AM Asia/Dhaka. S3 and Databricks matched at 10 records and 3,569 bytes. Validation, safe retry, catch-up, and checkpoint advancement passed. The 25-test exporter suite passed. Windows Databricks OAuth refresh remains a workstation limitation. [Exporter runbook](loan-export.md)
- Task #660728. The approved private backup bucket and first PROD backup passed the integrity checks. The eight artifacts and independent encrypted S3 readback matched their checksums. Six local backup tests and 13 mocked Terraform tests passed. Backups are manual. A full isolated restore and RTO/RPO measurements remain pending. [Backup runbook](backup-recovery.md)

## Week 3 CI verification, December 14

Operational DEV is libraflow-dev at 192.168.56.57. Native JCasC and the disabled main CI job were verified. Five selector tests and 42 application/exporter tests passed. Trivy blocked the candidate. Private checkout and ECR publishing remain pending. [Task evidence](../evidence/660735/README.md).
