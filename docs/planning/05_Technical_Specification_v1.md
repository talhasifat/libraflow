# Technical Specification v1

**LibraFlow | Architecture baseline v1.6 | 03 December 2026**\
**Status:** Proposed design for Checkpoint 1. No deployment, resource benchmark or acceptance result is asserted.

## 1. Design goals and constraints

Deliver the ten client must-haves in the BRD on a reproducible local VM and a single permitted AWS EC2 node. Prioritize independent releases, measured availability, data protection, minimal exposure and low cost. The [editable Draw.io XML](../architecture/LibraFlow_Architecture_v1.6.xml) contains the system architecture on page 01 and the release flow on page 02. Update the final specification to match as-built evidence.

## 2. Application inventory

The [local launcher](../../scripts/start-local.mjs) starts the React/Vite frontend and four backend services. The service configuration examples define the default ports and logical databases.

| Component | Stack | Local port | Data and messaging |
|---|---|---:|---|
| [Web frontend](../../frontend/vite.config.js) | React, Vite | 5173 | Proxies API calls to the four services |
| [User Service](../../services/user-service/.env.example) | Node.js, Express, Prisma | 3001 | PostgreSQL `users_db` |
| [Book Service](../../services/book-service/.env.example) | Node.js, Express, Mongoose | 3002 | MongoDB `books_db` |
| [Loan Service](../../services/loan-service/.env.example) | Python, FastAPI, SQLAlchemy | 3003 | PostgreSQL `loans_db`; publishes loan events to RabbitMQ |
| [Notification Service](../../services/notification-service/.env.example) | Python, FastAPI, PyMongo | 3004 | MongoDB `notifications_db`; consumes loan events from RabbitMQ |

The Loan Service calls the User Service to validate members and the Book Service to reserve and release copies. Its background tasks process the outbox and overdue loans. The Notification Service processes loan events in a background consumer. Verify configured ports, health checks and complete workflows during the Checkpoint 1 local run. The [BRD](02_BRD.md) records the earlier user-reported run.

## 3. Platform and rationale

| Layer | Selected approach | Why |
|---|---|---|
| Source | Private GitHub monorepo | Mandatory, traceable code and independent service builds |
| DEV | Vagrant + VirtualBox Ubuntu VM | Reproducible local VM, isolated test environment |
| PROD | Terraform + Cloud-init + Bash on EC2 | Declarative infrastructure; repeatable first boot; no manual setup |
| Orchestration | K3s, Kustomize base/overlays | Low-overhead Kubernetes and equivalent environments |
| Ingress | Traefik, internal ClusterIP | One node ingress, no paid AWS load balancer |
| Container registry | Private ECR per independently built image | Independent immutable versions and rollback |
| Delivery | Jenkins Docker/JCasC, SCM polling, Trivy, SSM Run Command | No public Jenkins webhook or SSH; tested automated release |
| Data | PostgreSQL, MongoDB and RabbitMQ with PVCs | Carry forward the application's data dependencies with service-owned databases and persistent storage |
| Security | SSM, IAM, RBAC, NetworkPolicies | Least privilege and minimal exposure |
| Observability | CloudWatch + Fluent Bit/metrics collector + SNS | Centralized per-service telemetry and alerting |
| Analytics | S3 raw + Databricks Free Edition | Mandatory data guideline; analytics outside limited EC2 |

## 4. AWS network and provisioning

Terraform owns one custom VPC with approved CIDR, one public subnet in one AZ, attached Internet Gateway, associated public route table (local VPC route and 0.0.0.0/0 to IGW), DNS resolution/hostnames enabled, and dedicated application security group. EC2 t3a.medium (2 vCPU, 4 GiB nominal), automatically assigned public IPv4, IMDSv2, encrypted gp3 <=30 GB and instance profile. Region, CIDR, AMI ID and budget are TBD. No NAT gateway, Elastic IP or AWS load balancer. Default NACL initially; validate rules and routes. External API services (ECR, S3, SSM, CloudWatch) are outside VPC and reached via outbound HTTPS.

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

All created roles carry five required tags and boundary `BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY`. All resources use official naming/tags, including Environment=prod on shared AWS ECR. See [guideline analysis](01_Guideline_Analysis.md).

| Identity | Access intent |
|---|---|
| Terraform operator | Assigned scoped creation/destruction permissions; MFA |
| Jenkins | Push to intended ECR repos, authorized SSM Run Command on assigned instance; protect credentials |
| EC2 role | SSM managed-node operations, ECR pull/auth, authorized monitoring and bootstrap only |
| Export job | Write only to own raw bucket, read Databricks token; scoped role required |
| Backup / restore | Backup write / recovery read on designated bucket; separate access as feasible |
| Scheduler | Start/stop assigned instance; restricted resource scope |

K3s service accounts do not automatically assume AWS roles. Implement and prove short-lived, workload-specific credentials for AWS-enabled jobs (e.g. restricted credential broker / role assumption from trusted execution context, subject to permissions); block ordinary pod access to IMDS and avoid distributing broad node credentials. This mechanism is a design blocker until validated. Restrict role trust policies, SSM documents and commands; SSM Run Command is powerful node access. Session Manager replaces open SSH; Parameter Store SecureString supplies secrets using authorized retrieval to Kubernetes Secrets (encryption at rest and RBAC). DEV uses git-ignored local configuration; never commit credentials. Rotate leaked secrets and report immediately.

## 6. Container registry and workloads

Use one private repository per independently built app image, shared between DEV and PROD. Candidate images are immutable Git SHA tags; record and deploy exact digest. Approval restricts PROD deployment rather than copying/rebuilding the image. Shared repositories do not enforce registry-level environment isolation. Configure image scanning and lifecycle retention of active and previous approved digests. Create from IaC, not console. Actual repository count/name pending inventory. Keep base images pinned; mirror only if justified. ECR pull authentication needs explicit provider or startup and periodic secret refresh in both environments; ensure token refresh succeeds after nightly shutdown.

| Workload | DEV | PROD |
|---|---:|---:|
| Frontend and stateless APIs | 1 | 2 |
| Background worker | 1 | 2 if concurrency-safe; otherwise 1 until proven |
| PostgreSQL, MongoDB, RabbitMQ (proposed) | 1 each | 1 each |
| Backup/export | Scheduled | Scheduled |

Use Deployment for stateless workloads, StatefulSet and local-path PVC for stateful workloads; PROD storage on encrypted EBS. Separate service-owned credentials and logical databases as required by actual code. RabbitMQ durable queue/message recovery strategy must be tested. Local PV survives pod recreation, not necessarily node/disk loss. Use Kustomize environment overlays and resource requests/limits, readiness/liveness/startup checks, graceful termination, immutable image references and versioned config. Do not claim HA: both replicas share one EC2 and data workloads are single replica.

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

Do not estimate fit from app size alone. Record actual Docker usage locally (`docker stats --no-stream`, sampled over time), then repeat with K3s (`kubectl top nodes`, `kubectl top pods -A --containers`, `kubectl describe nodes`; metrics server required). Profile idle, startup, normal workflow, representative concurrency, background work, backups/export and rolling release. Capture repeated CPU/memory peaks, disk, OOM/restarts/throttling and latency. Account for both replicas, OS/K3s, Traefik, collectors, jobs, image pulls, database cache, terminating pods and burstable CPU behavior. Test on assigned EC2. Record exact workload profile and load duration; use continuous request testing.

| Workload | PROD replicas | Measured CPU typical/peak | RAM typical/peak | Requests CPU/RAM | Limits CPU/RAM |
|---|---:|---|---|---|---|
| Frontend | 2 | TBD | TBD | TBD | TBD |
| Each actual business service (add row per service) | 2 if stateless/concurrency-safe | TBD | TBD | TBD | TBD |
| Each actual stateful dependency | 1 | TBD | TBD | TBD | TBD |
| System / monitoring / scheduled jobs | As observed | TBD | TBD | TBD | TBD |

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

Backup PostgreSQL/MongoDB via appropriate consistent dump jobs every six hours during operation and before shutdown; include required RabbitMQ durability/configuration recovery and verify recovery scope. S3 backups private/encrypted/versioned with approved lifecycle (proposed 14 days, subject to review); verify checksum and restore test. Restore on recreated node from Terraform/bootstrap/manifests and S3; measure elapsed recovery and data loss (proposed RTO <=30 min, RPO <=6 h, not measured). Rehearse pod kill, DB pod recreation, bad release and full node rebuild. EventBridge scheduled stop/start on working days with startup health and address discovery; ensure backups and exports finish first, catch up missed dates and report failures. Check costs twice weekly, estimate monthly run hours plus EBS, ECR, S3, public IPv4, CloudWatch and other usage; no invented rate/budget. Destroy all created resources at handover, including retained storage and backend after safe state handling.

## 10. Data engineering sequence

Export new and changed records from application DB(s) during working hours, using date parameter and reliable incremental watermark. Save exact file to private S3 raw bucket (`trainee-<id>-libraflow-s3-data-raw`, date partitions; do not edit or delete original raw files during engagement). Same job pushes same file to private Unity Catalog volume via Databricks Files API. Use scoped export role and token in `/trainee-<id>/libraflow/databricks-token`; avoid exposing PII. Schedule Databricks job after confirmed upload and alert on export/upload failure. Databricks does not pull S3. Define jobs/tables/dashboard in Git and deploy with CLI/Asset Bundles. Bronze → silver Delta types, dedup, null and privacy handling → gold daily aggregates and AI/BI dashboard. Validate nonempty/reason, business ID uniqueness, required fields, allowed values, source totals. Fail job and preserve previous valid report on failed quality checks; email date/step/reason. Date-parameter MERGE, safe rerun/backfill and rebuild silver/gold from raw. Keep quotas small; test Week 1 complete path once; later show multi-day automatic history, report, failed check/email, rerun and rebuild proof. Exact business metrics and data generator depend on verified application domain.

## 11. Validation and open items

| Gate | Evidence | Status |
|---|---|---|
| CP1 | Local run, service inventory, approved plan/spec, Databricks end-to-end sample | Pending verification |
| CP2 | IaC rebuild, both environments, tags, replica fit, secure startup | Planned |
| CP3 | One-service release, same digest, zero-downtime bad-release rollback, alerts/SLO | Planned |
| CP4 | Restore measurements, security checks, daily data pipeline, cost and final documents | Planned |
| Handover | Final release declaration, slides, destroy and cleanup | Planned |

Open items include the assigned region, CIDR, trainee ID and budget, along with deployment routes and TLS trust, job IAM isolation, SSM permissions, ECR auth refresh, capacity and worker concurrency, SLO and RTO/RPO agreement, and runtime evidence for the local app and Databricks. Keep each risk visible in Redmine. See [decision records](06_Decision_Records.md).

**Sources:** H §§3–6; A §§1–5; D §§1–6; T §5; V pages 01–02. Proposed implementation details derive from v1.6 and discussion; no outside measurements used.
