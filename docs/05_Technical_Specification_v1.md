# Technical Specification v1

## CP3 operational evidence · December 21

PROD publishes one-minute readiness and heartbeat from the node to CloudWatch. CloudWatch uses the independent AWS EC2 status checks and the existing SNS destination for ALARM and OK. Seventeen alarms cover host and EC2 health, heartbeat, Kubernetes API, workload replicas, application readiness, backing stores and ingress. The controlled Notification failure produced HTTP 503 at 09:16:00 Dhaka and ALARM at 09:19:47. HTTP 200 returned at 09:21:37 and CloudWatch returned OK at 09:25:47. The owner confirmed both Gmail messages. Exact receipt timestamps are unavailable. [Alarm inventory](https://redmine.bjitgroup.com/attachments/230764) · [Failure and recovery](https://redmine.bjitgroup.com/attachments/230427)

The PROD SLO window is 07:45–00:00 Asia/Dhaka on enabled working dates. Each service has 975 expected minute slots. Its objectives are at least 99% successful divided by expected, and successful-probe p95 below 500 ms. Also report successful divided by observed and observed divided by expected, with counts of failed and missing slots. The December 21 partial capture recorded 480 expected slots, 400 successes for four services and 393 successes for Notification. Each service had 80 missing opening slots. The December 22 automatic startup and full-day measurements remain pending. [Partial measurement](https://redmine.bjitgroup.com/attachments/230768)

Jenkins uses immutable digests, DEV and Trivy checks, and a signed human decision before PROD. The Helm writer returns before the read-only rollout watch starts. The guard requires a confirmed failure, supported exporter checks and protected-state verification before Helm rollback. Build 39 restored revision 34 as revision 36 after the Frontend in revision 35 failed readiness. All 3,556 sampled requests passed and the same-key borrow and retry overlapped rollback and returned one loan. Build 40 later completed a separate signed cleanup release as protected PROD revision 37. [Verified rehearsal](https://redmine.bjitgroup.com/attachments/230750) · [Build 40 and Build 26 trace](https://redmine.bjitgroup.com/attachments/230765)

**Project:** LibraFlow | **Engineer:** Talha Hossain SIfat | **Trainee ID:** 30260  
**Revision:** 04 December 2026 | **Timezone:** Asia/Dhaka | **Status:** Revised for review; lead approval pending.  
**Architecture baseline:** v1.7 (documentation revision of v1.6). Local Docker and direct Databricks results are user-reported; Kubernetes and AWS target design are not deployed or accepted by this document.

## 1. Design goals and constraints

Deliver the ten client must-haves in the BRD on a reproducible local VM and a single permitted AWS EC2 node. Prioritize independent releases, measured availability, data protection, minimal exposure and low cost. Architecture: [editable Draw.io XML](architecture/LibraFlow_Architecture_v1.7.xml), page 01 system architecture, page 02 release flow and page 03 data path status. Update the final specification to match as-built evidence.

## 2. Application inventory

The following eight containers have been run locally. Five application images use multi-stage Dockerfiles and non-root users. The application uses Node.js and Python services (reported); Python Loan Service owns PostgreSQL loan data. Confirm the other service languages, data ownership, ports and versions from the repository before writing Kubernetes manifests.

| Component | Role / confirmed information | DEV replicas | PROD target |
|---|---|---:|---:|
| Frontend | User interface; Alpine image | 1 | 2 |
| User Service | User/registration functions | 1 | 2 if stateless |
| Book Service | Catalog and inventory functions | 1 | 2 if stateless |
| Loan Service | Python; borrow/return; PostgreSQL `loans_db.public.loans` | 1 | 2 if stateless |
| Notification Service | RabbitMQ notification workflow; consumer concurrency to verify | 1 | 1 initially; 2 after safety test |
| PostgreSQL | Relational data; Loan Service schema confirmed | 1 | 1 |
| MongoDB | Document data; owner to verify | 1 | 1 |
| RabbitMQ | Asynchronous messaging | 1 | 1 |

**Local execution:** repository `D:\LibraFlow`. The root `compose.yaml` runs `libraflow-compose` and applies Prisma and Alembic migrations. Alpine is used for frontend and Node.js services; Debian slim for Python dependency compatibility. From a fresh checkout run `node scripts/configure-compose.mjs` once (generated configuration is Git-ignored), then `docker compose up --build --wait`. Local URL: `http://127.0.0.1:8080`.

**Reported results:** eight healthy containers; two concurrent workflows passed (registration, catalog, borrowing, inventory, return, RabbitMQ notifications). Replaying a borrow returns HTTP 200 for the existing loan after the fix. Eight sample books seeded; librarian sign-in and admin access tested. A separate borrow and return of The Atlas of Quiet Places at 09:55:24 and 09:55:34 Dhaka time on Dec 4 produced one `RETURNED` loan row, one borrow and one return. Keep `.env.librarian` Git-ignored and never expose its contents. Benchmark containers/volumes were removed. No Kubernetes or cloud acceptance is implied.

Eligibility still requires verification of service-owned data, direct service calls, application versions and communication contracts; two storage technologies, multiple languages and background notifications are present in the reported inventory. The first Git commit must be checked separately.

## 3. Platform and rationale

| Layer | Selected approach | Why |
|---|---|---|
| Source | Private GitHub monorepo | Mandatory, traceable code and independent service builds |
| DEV | Vagrant + VirtualBox Ubuntu VM | Reproducible local VM, isolated test environment |
| PROD | Terraform + Cloud-init + Bash on EC2 | Declarative infrastructure; repeatable first boot; no manual setup |
| Orchestration | K3s, Kustomize base/overlays | Low-overhead Kubernetes and equivalent environments |
| Ingress | Traefik, internal ClusterIP | One node ingress, no paid AWS load balancer |
| Container registry | Private ECR per independently built image | Independent immutable versions and rollback |
| Delivery | Jenkins Docker/JCasC, SCM polling, Trivy, SSM Run Command | No public Jenkins webhook or SSH; intended automated release |
| Data | PostgreSQL, MongoDB, RabbitMQ with PVCs (planned Kubernetes storage) | Preserve existing app dependencies; ownership and persistence |
| Security | SSM, IAM, RBAC, NetworkPolicies | Least privilege and minimal exposure |
| Observability | CloudWatch + Fluent Bit/metrics collector + SNS | Centralized per-service telemetry and alerting |
| Analytics | S3 raw + Databricks Free Edition | Mandatory data guideline; analytics outside limited EC2 |

## 4. AWS network and provisioning

Terraform owns one custom VPC with approved CIDR, one public subnet in one AZ, attached Internet Gateway, associated public route table (local VPC route and 0.0.0.0/0 to IGW), DNS resolution/hostnames enabled, and dedicated application security group. EC2 t3a.medium (2 vCPU, 4 GiB nominal), automatically assigned public IPv4, IMDSv2, encrypted gp3 <=30 GB and instance profile. AWS access is available. Region, CIDR, AMI ID, budget, MFA and specific permissions still need confirmation; no new AWS provisioning without the engineer’s approval. No NAT gateway, Elastic IP or AWS load balancer. Default NACL initially; validate rules and routes. External API services (ECR, S3, SSM, CloudWatch) are outside VPC and reached via outbound HTTPS.

| Direction | Port / protocol | Rule |
|---|---|---|
| Inbound | TCP 443 | Allow only intended clients/public access as approved |
| Inbound | TCP 80 | Optional redirect, only if justified |
| Inbound | 22, 6443, 10250, DB/broker, NodePort, other | No public allow rules |
| Outbound | TCP 443 | AWS endpoints, Databricks, approved internet dependencies |
| Outbound | TCP 80 / other | Only as needed by validated bootstrap/DNS/time requirements |

Security groups are stateful allow rules. Kubernetes NetworkPolicies control internal communications: default deny, explicit ingress/egress for DNS, Traefik routes, service dependencies, data and approved external access. Verify blocked traffic. Traefik exposes only intended paths; ClusterIP for internal endpoints. Validate node-local ingress configuration without provisioning AWS LB resources. TLS trust and address-change handling remain open; use approved free/private trust strategy, not insecure certificate bypass. Discover current public IPv4 after each start; SSM deployment targets instance ID.

Terraform creates resources and cloud-init user data supplies initial server configuration: pin dependencies, configure OS, install and enable K3s and SSM Agent, configure encryption/auth and emit readiness evidence. No secrets in user data, state or logs. Cloud-init first-boot work is separate from subsequent systemd startup. Wait for bootstrap completion, SSM registration and K3s health before workload deployment. On stop/start, K3s automatically restarts; verify recovery, image auth and public address discovery. Cloud-init has no separate service charge; compute and associated AWS usage are billed normally. Use private versioned encrypted S3 state with locking and documented backend bootstrap/destroy order.

## 5. IAM and secrets

All created roles carry five required tags and boundary `BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY`. All resources use `trainee-30260-libraflow-` naming, `Owner=trainee-30260`, `Project=libraflow`, `Environment=prod`, `CostCenter=bjit-academy-ysd6-devops-cloud-final-project` and resource-specific `Name` (including shared AWS ECR). See [guideline analysis](01_Guidelines_Analysis.md).

| Identity | Access intent |
|---|---|
| Terraform operator | Assigned scoped creation/destruction permissions; MFA |
| Jenkins | Push to intended ECR repos, authorized SSM Run Command on assigned instance; protect credentials |
| EC2 role | SSM managed-node operations, ECR pull/auth, authorized monitoring and bootstrap only |
| Export job | Write only to own raw bucket and read its Databricks token; no broad node credentials; separate authorized read role for recovery/replay |
| Backup / restore | Backup write / recovery read on designated bucket; separate access as feasible |
| Scheduler | Start/stop assigned instance; restricted resource scope |

K3s service accounts do not automatically assume AWS roles. Implement and prove short-lived, workload-specific credentials for AWS-enabled jobs (e.g. restricted credential broker / role assumption from trusted execution context, subject to permissions); block ordinary pod access to IMDS and avoid distributing broad node credentials. This mechanism is a design blocker until validated. Restrict role trust policies, SSM documents and commands; SSM Run Command is powerful node access. Session Manager replaces open SSH; Parameter Store SecureString supplies secrets using authorized retrieval to Kubernetes Secrets (encryption at rest and RBAC). DEV uses git-ignored local configuration; never commit credentials. Rotate leaked secrets and report immediately.

## 6. Container registry and workloads

Use one private repository per independently built app image, shared between DEV and PROD. Candidate images are immutable Git SHA tags; record and deploy exact digest. Approval restricts PROD deployment rather than copying/rebuilding the image. Shared repositories do not enforce registry-level environment isolation. Configure image scanning and lifecycle retention of active and previous approved digests. Create from IaC, not console. Plan five repositories for the five app images using `trainee-30260-libraflow-ecr-<service>` (frontend, user-service, book-service, loan-service, notification-service are proposed suffixes; confirm exact mapping in the application repository README). If a separately built export/backup image is needed, use an approved separately named repository. No ECR creation is claimed. Keep base images pinned; mirror only if justified. ECR pull authentication needs explicit provider or startup and periodic secret refresh in both environments; ensure token refresh succeeds after nightly shutdown.

| Workload | DEV | PROD |
|---|---:|---:|
| Frontend and stateless APIs | 1 | 2 |
| Background worker | 1 | 2 if concurrency-safe; otherwise 1 until proven |
| PostgreSQL, MongoDB, RabbitMQ | 1 each | 1 each |
| Backup/export | Scheduled | Scheduled |

Use Deployment for stateless workloads, StatefulSet and local-path PVC for stateful workloads; PROD storage on encrypted EBS. Separate service-owned credentials and logical databases as required by actual code. Run Prisma/Alembic migrations through controlled jobs; do not allow two replicas to race on schema changes. Keep migrations compatible with the previous application release or require a tested recovery strategy. RabbitMQ durable queue/message recovery strategy must be tested. Local PV survives pod recreation, not necessarily node/disk loss. Use Kustomize environment overlays and resource requests/limits, readiness/liveness/startup checks, graceful termination, immutable image references and versioned config. Do not claim HA: both replicas share one EC2 and data workloads are single replica.

```yaml
# Proposed stateless PROD deployment settings (not a complete manifest)
spec:
  replicas: 2
  minReadySeconds: 10
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
```

Readiness prevents traffic to unready pods. Keep old pods until replacements are available, drain in-flight requests and use backward-compatible DB/schema changes. Serialize affected-service releases to control peak capacity. Two replicas are a decision; actual ability to sustain two plus surge is unverified.

## 7. Capacity plan and measurement protocol

### 7.1 Local measurements (04 Dec, user-reported)

| Container | Idle RAM (MiB) | Sampled workflow peak (MiB) | Image size (MiB) | PROD target replicas |
|---|---:|---:|---:|---:|
| Frontend | 7.5 | 9.1 | 8.2 | 2 |
| User Service | 30.6 | 33.1 | 150.3 | 2 |
| Book Service | 38.2 | 42.2 | 68.2 | 2 |
| Loan Service | 78.4 | 80.4 | 70.8 | 2 |
| Notification Service | 58.1 | 59.7 | 60.6 | 1–2 (verify) |
| PostgreSQL | 43.5 | 47.3 | 111.9 | 1 |
| MongoDB | 222.8 | 201.9 | 305.7 | 1 |
| RabbitMQ | 126.4 | 166.7 | 80.5 | 1 |
| **Sum (one each)** | **605.5** | **640.4** | **856.2** | — |

Idle is the average of three samples after startup. The peaks are individual maxima from a short two-workflow test; their sum is not a simultaneous peak. MongoDB’s idle average exceeds its workflow maximum, so use the higher observed value for planning and retest. MongoDB plus RabbitMQ account for 57.7% of idle RAM. Image sizes are not a disk-capacity guarantee (layers may be shared and persistent data/logs grow).

### 7.2 Replica budget (illustrative, not a limit)

| Scenario | Workload instances | Sum of higher idle/peak observation per instance (MiB) |
|---|---:|---:|
| Local, one each | 8 | 661.3 |
| PROD, two frontend/User/Book/Loan; one Notification and each dependency | 12 | 826.1 |
| PROD, two of all five app components if worker proven safe | 13 | 885.8 |
| Same 13 plus one extra Loan pod during rollout | 14 | 966.2 |

These arithmetic estimates omit the OS, K3s, ingress, metrics, logging, database growth, image pulls, backup/export jobs and terminating pods. Real multi-replica load may differ. CPU data is not supplied. Do not use these values as resource requests or limits. The single `t3a.medium` has 4 GiB and 2 vCPU nominal, less available to Kubernetes workloads.

### 7.3 Set requests and limits in Week 2

Start with the local measurements; repeat with `docker stats --no-stream`, `kubectl top nodes`, `kubectl top pods -A --containers` (metrics server) and `kubectl describe nodes`. Measure CPU/RAM at startup, steady use, longer concurrent workflows, migration, notification bursts, backup/export and one extra replacement pod. Check disk, restarts, OOM (out-of-memory kills), CPU throttling, latency and CPU credits. Record actual per-service requests (what the scheduler reserves) and limits (maximum allowed use) in manifests and this table after tests. Reserve extra memory above observed use; avoid setting a limit equal to a short test peak. Serialize releases to avoid multiple surge pods across services.

| Workload | CPU request / limit | Memory request / limit | Validation |
|---|---|---|---|
| Frontend | TBD after measurement | TBD after measurement | K3s load/startup test pending |
| User Service | TBD after measurement | TBD after measurement | K3s load/startup test pending |
| Book Service | TBD after measurement | TBD after measurement | K3s load/startup test pending |
| Loan Service | TBD after measurement | TBD after measurement | K3s load/startup test pending |
| Notification Service | TBD after measurement | TBD after measurement | K3s load/startup test pending |
| PostgreSQL | TBD after measurement | TBD after measurement | K3s load/startup test pending |
| MongoDB | TBD after measurement | TBD after measurement | K3s load/startup test pending |
| RabbitMQ | TBD after measurement | TBD after measurement | K3s load/startup test pending |
| OS / K3s / ingress / telemetry / jobs | Measure separately | Measure separately | Overhead and reserve pending |

**Scheduling gate:** sum resource requests of scheduled pods, including one extra replacement pod and concurrent jobs, must fit measured Kubernetes node allocatable CPU and memory. Do not subtract OS reservations twice if already excluded from allocatable. **Runtime gate:** aggregate observed peak use plus operational reserve must fit usable node capacity, with no OOM, unsafe throttling or disk pressure. Measure CPU credits/baseline and disk growth; budget log/image cleanup and backups. `4096 MiB` and `2000m` are nominal capacity, not allocatable. Establish headroom with measurements. If fit fails, tune and retest; seek lead approval for any replica exception, never exceed AWS rules.

## 8. Release sequence (architecture page 02)

1. Poll GitHub main; identify changed services and shared dependencies from a known last successful baseline.
2. Run automated tests; fail on test errors. Build each affected image once; Trivy scan and stop on selected HIGH/CRITICAL policy violations (record approved exception procedure if needed).
3. Push immutable tag to service ECR and record image digest. Deploy DEV with Kustomize; wait for readiness and run smoke/integration checks.
4. Archive DEV success for exact service and digest; obtain only manual gate, authorized approval. Persist approved digest; do not rebuild or copy.
5. Preflight PROD capacity, SSM readiness and credentials; execute deployment through SSM Run Command targeting instance ID. Check command exit status and rollout. Run continuous traffic test, smoke tests and resource checks.
6. On success record digest and evidence. On failure restore previous known-good digest and verify; alert on failed rollback. Protect prior images and manifests. Ensure rollback works without incompatible DB changes; test both successful and bad releases with requests across transition. No claim of zero downtime until demonstrated.

## 9. Monitoring, backup and lifecycle

Collect logs and service/host metrics; use per-service readiness/error/latency measurements and external ingress probe (resolve current IP and trust TLS) plus internal health checks. Publish to CloudWatch, configure dashboards/alarms, SNS email and seven-day log retention. Proposed SLO: 99% successful availability and p95 <500 ms during agreed service hours; negotiate scope/measurement before treating as accepted. Exclude scheduled shutdown only if lead agrees and report actual downtime transparently. Alert on unexpected missing data during service hours, resource pressure and failed jobs. Optional health probe Lambda only if necessary and permitted; do not assume permissions.

Backup PostgreSQL/MongoDB via appropriate consistent dump jobs every six hours during operation and before shutdown; include required RabbitMQ durability/configuration recovery and verify recovery scope. S3 backups private/encrypted/versioned with approved lifecycle (proposed 14 days, subject to review); verify checksum and restore test. Restore on recreated node from Terraform/bootstrap/manifests and S3; measure elapsed recovery and data loss (proposed RTO <=30 min, RPO <=6 h, not measured). Rehearse pod kill, DB pod recreation, bad release and full node rebuild. EventBridge (with approved start/stop target and scoped role) schedules only working days in Asia/Dhaka; exclude Saturdays/Sundays, Dec 16 and 25. Start health checks and refresh credentials before use; discover changing public IP. Finish backup/export before shutdown or report and recover missed work. No automatic holiday/weekend start. Check costs twice weekly, estimate monthly run hours plus EBS, ECR, S3, public IPv4, CloudWatch and other usage; no invented rate/budget. Destroy all created resources at handover, including retained storage and backend after safe state handling.

## 10. Data engineering sequence

### 10.1 Current feasibility result (Dec 4)

| Item | Actual evidence / status |
|---|---|
| Source | Python Loan Service, PostgreSQL `loans_db.public.loans`, internal Compose `postgres:5432`; schema in `services/loan-service/app/database.py` and initial Alembic migration |
| Test file | JSON Lines export of one test loan with loan/book fields; read-only source query |
| Databricks | Free Edition, CLI v1.30.0 on Windows, OAuth profile `libraflow`; managed volume `workspace.default.libraflow_checkpoint1` |
| Volume path | `/Volumes/workspace/default/libraflow_checkpoint1/loans/date=2026-12-04/loans-f1680d7bbd71.jsonl` |
| Data integrity | Downloaded file SHA-256 matched; SQL confirmed 1 loan, 1 borrow, 1 return, 1 RETURNED status |
| Evidence ID | SQL statement `01f1ef98-c3be-1b08-b26c-f36e7e1903c0` |
| Remaining | S3 deferred pending approval; repeatable exporter, defined Databricks job and full source-to-job reconciliation pending |

The tested path was local PostgreSQL → JSONL → Databricks CLI push → volume → SQL. PostgreSQL was not exposed publicly. This was a manual test, not the full CP1 pipeline. Workspace credentials and personal data must not appear in code, images, evidence or logs.

### 10.2 Target flow and scheduling

1. A lightweight Python exporter reads new/changed rows with `updated_at`. Use a date parameter in Asia/Dhaka, explicit time boundaries (start included/end excluded), and a saved successful extraction position so missed days and late updates are not lost. Test timestamp ties and retries. Do not advance the position until raw data is safely retained and upload is confirmed.
2. Write the exact exported JSONL once to private encrypted S3 `trainee-30260-libraflow-s3-data-raw`, under `loans/date=YYYY-MM-DD/`. Use unique file names/checksums and never overwrite or delete retained raw files during the engagement. The same exporter pushes those exact bytes to a private Unity Catalog volume using Files API. Databricks does not pull S3. A separately authorized recovery process can re-upload retained S3 files if needed; normal export access remains write-only to raw S3 and read-only to the Databricks token.
3. Schedule a defined Databricks job after successful upload. Use a lightweight Kubernetes CronJob or approved scheduled execution on the platform before shutdown. Prevent overlapping exports, catch up missed dates, and alert if export/upload fails. Schedule no platform work on non-working days; explicitly report no activity or process a missed date after restart. Verify that daily reporting windows cover all records through the shutdown cutoff and do not label partial days as complete.
4. Define the jobs, tables and dashboard in Git and deploy with Databricks CLI/Asset Bundles. Use `/trainee-30260/libraflow/databricks-token` (Parameter Store SecureString) and an approved scoped export identity for unattended runs; browser OAuth was only the local feasibility test. Verify exact service/account permissions and use the least access needed. Keep compute within Free Edition limits.

### 10.3 Data processing and report correctness

| Layer | Purpose |
|---|---|
| Bronze | Load the raw files with source date, file identity and checksum information; keep original data recoverable. |
| Silver | Clean types, remove or mask personal information, validate required fields and retain one current row per loan. Use MERGE by actual loan business key with latest `updated_at`; older reruns must not replace newer data. |
| Gold | Publish daily borrow and return totals using `borrowed_at` and `returned_at` in Asia/Dhaka. A return updates the same loan row, so recompute all affected event dates when a record changes. Other metrics only after schema/definition verification. |
| Dashboard | Show business totals, last successful report date and trends without personal details. |

Every load must check non-empty data (or record a valid no-activity reason), business key uniqueness, required fields, correct status/date/value ranges and source counts/totals for the extracted batch. Compare batch totals with the same source snapshot, not all historical silver rows. Run checks before publishing gold; failed loads must leave the last valid report available and send email with date, step and reason. Use date-based reruns without duplicate data, replay retained raw through the exporter/recovery path, and prove backfill and rebuild of silver/gold in a safe scope. Keep a synthetic activity generator if needed. Start automated history by Dec 21 and finish full quality/report proof by Dec 24. CP1 requires the full initial path before acceptance; if incomplete, report and replan before CP2.

## 11. Validation and open items

| Gate | Evidence | Status |
|---|---|---|
| CP1 | Local run, BRD/WBS/plan/spec, Redmine hierarchy, full Databricks path | Local/direct SQL passed; S3/job and approval outstanding |
| CP2 | IaC rebuild, both environments, tags, replica fit, secure startup | Planned |
| CP3 | One-service release, same digest, zero-downtime bad-release rollback, alerts/SLO | Planned |
| CP4 | Restore measurements, security checks, daily data pipeline, cost and final documents | Planned |
| Handover | Final release declaration, slides, destroy and cleanup | Planned |

Open: repository URL, exact service routes/ownership/versions, region/CIDR/budget, AWS permissions, TLS trust, job IAM isolation, SSM permissions, ECR authentication after restart, CPU/longer load/capacity/worker concurrency, approved SLO and recovery targets, full S3/job proof and lead approval. Keep each risk visible in Redmine. See [decision records](06_Decision_Records.md).

## 12. Repository and engineering standards

- Use the private monorepo; retain actual project directory conventions. Protect the main branch where supported, work in short-lived task branches and merge reviewed, tested changes. Proposed branch naming: `task/<ticket-id>-<short-name>`; commit messages use `refs #<actual-id>` and a clear action. Never rewrite pushed history.
- Pin application/base-image and platform versions. Store declarative IaC, Kubernetes bases/overlays, Jenkins configuration, data jobs and documentation in Git. Keep generated credentials, local cache and environment files ignored. Maintain a release record of commit, service, digest, migration version and approval; retain prior known-good release artifacts. Proposed final tag `v1.0.0` only if consistent with actual version history.
- Update final specification to match actual commands, ports, versions, measured limits, security tests and release/recovery results. Keep ADRs for material changes. Do not present this proposed design as deployed.

## 13. Simple technical terms

| Term | Meaning in LibraFlow |
|---|---|
| DEV / PROD | Local test environment / live AWS environment. |
| VM / EC2 | Virtual machine / AWS virtual server. |
| IaC | Infrastructure defined and rebuilt from code. |
| K3s / Kustomize | Lightweight Kubernetes / shared deployment files with environment-specific settings. |
| Replicas / surge | Copies of a running service / extra temporary pod during an update. |
| Requests / limits | Resources reserved by Kubernetes / maximum resources a container may use. |
| ECR / digest | Private image registry / exact image identifier. |
| CI/CD | Automatic testing, building and delivery of changes. |
| IAM / SSM | AWS access permissions / secure AWS management and configuration. |
| PVC | Request for storage that survives pod recreation. |
| SLO / p95 | Agreed service target / response-time threshold met by 95% of measured requests. |
| RTO / RPO | Time to recover / maximum acceptable data loss expressed in time. |
| JSONL / Delta | One JSON record per line / managed analytics table format. |
| MERGE | Update an existing row or insert a new one by key, without duplicate loans. |
| ADR | Short record explaining an engineering decision. |

**Sources:** H §§3–6; A §§1–5; D §§1–6; R §§2–8; T §5; architecture v1.6/v1.7; Day 4 reported implementation and measurements. Actual repository, raw logs and AWS resources were not inspected here.
