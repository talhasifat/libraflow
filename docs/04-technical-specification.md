# LibraFlow technical specification

**Version 2.1 · 24 December 2026 · MH10 · Release baseline**

[Operations](06-runbook.md) · [Recovery](07-recovery.md) · [Decision register](adr/README.md) · [Cost](08-cost-report.md) · [Proof and open decisions](checkpoint-04.md)

LibraFlow replaces separate catalog, lending and notification records with one member workflow. Librarians manage inventory. Members find, borrow and return books and see notifications. The daily report counts business events by Dhaka date. The two single-node clusters support a training library with restricted access. Neither provides host failover.

![LibraFlow architecture v4.1 showing application, release, monitoring, backup and reporting paths](architecture/LibraFlow_Architecture_v4.1.drawio.png)

[Editable Draw.io source (v4.1)](architecture/LibraFlow_Architecture_v4.1.drawio) · [Release source](https://github.com/talhasifat/libraflow/commit/44e1a9719474cab841e257351485480374bd5be5) · [Documentation baseline](https://github.com/talhasifat/libraflow/commit/6bf8aceeddd3c29e878e46285de1dd2494f50f04)

## Request and persistence contract

Traefik forwards the browser origin to Frontend. [NGINX](../frontend/nginx.conf.template) serves the React application and forwards the four API prefixes to `/api/v1/` on private Kubernetes Services. The [chart](../helm/libraflow/templates/applications.yaml) builds service addresses from the release, component, namespace and cluster DNS domain. A browser never needs cluster DNS.

| Workload | Port and path | Responsibility | DEV / PROD replicas |
|---|---|---|---|
| Frontend | 8080, `/` | Catalog, member, loan and librarian UI, same-origin proxy | 1 / 2 |
| User Service | 3001, `/users-api/api/v1/` | Registration, authentication and roles. Signs tokens. Prisma migrates PostgreSQL `users_db` | 1 / 2 |
| Book Service | 3002, `/books-api/api/v1/` | Catalog, copies and reservations in MongoDB `books_db` | 1 / 2 |
| Loan Service | 3003, `/loans-api/api/v1/` | Borrow, return, due dates and outbox in PostgreSQL `loans_db`. Alembic migrations | 1 / 2 |
| Notification Service | 3004, `/notifications-api/api/v1/` | Consumes RabbitMQ events and stores in-app messages in MongoDB `notifications_db` | 1 / 1 |

Loan checks User and Book through internal HTTP. Preserve the idempotency key on retry. A loan change and its outbox event commit together. Publication to RabbitMQ and deduplication by event ID allow asynchronous delivery. A delayed notification is insufficient reason to repeat a borrow. Check the loan, reservation and outbox first. No transaction spans the two databases and broker.

Each [store](../helm/libraflow/templates/stores.yaml) has one StatefulSet replica. PostgreSQL uses TCP 5432, MongoDB 27017 and RabbitMQ AMQP 5672. The chart requests 3, 3 and 2 GiB respectively. PROD also has a 1 GiB exporter checkpoint claim. Local volumes survive pod replacement. Losing the root disk can lose every claim.

## Hosts and access

| Boundary | DEV | PROD |
|---|---|---|
| Host | [Vagrant](../vagrantfile) and VirtualBox Ubuntu 24.04, 8 GiB, four observed vCPUs via override, default three | [Ubuntu 24.04 EC2](../infra/terraform/aws/prod/compute.tf), t3a.medium, 2 vCPU, 4 GiB, standard credits, encrypted 30 GiB gp3 |
| K3s | One server, `libraflow-dev`, Helm Secret driver, local-path | One server, `libraflow-prod`, Helm ConfigMap driver, `libraflow-local-retain` |
| Client | Host-only VM address for testing. NAT for outbound access | Dynamic public IPv4, office allowlist on TCP 80 only. Refresh the approved origin after restart. No dependency on public DNS |
| Administration | Vagrant SSH and guest kubeconfig | Session Manager, private K3s TLS 6443 via local 16443, pinned CA and scoped RBAC |
| Configuration | [DEV values](../helm/libraflow/values-dev.yaml), private local credentials and node ECR provider | [PROD profile](../helm/libraflow/values-prod.yaml) plus protected overlays and digests, SSM SecureStrings and instance role |

The PROD VPC has one public subnet and an internet gateway. Recover the actual CIDRs, AZ, office addresses and AMI from protected inputs. Keep clear of pod `10.42.0.0/16` and Service `10.43.0.0/16` ranges. There is no NAT gateway, load balancer or public SSH, Kubernetes, store or monitoring endpoint. The office HTTP route has **no transport confidentiality** under the instructor restriction. Use synthetic accounts. Administrative TLS is separate.

The [PROD bootstrap](../infra/terraform/aws/prod/cloud-init/bootstrap.sh) pins K3s v1.35.10+k3s1 and Helm v3.22.1. Service DNS follows `libraflow-<component>.<namespace>.svc.cluster.local`. The exporter uses a [private credential broker](../infra/k3s/loan-export-broker.py) on TCP 9443, closed at the EC2 security group.

Vagrant gives a repeatable, larger test host without a second cloud server. K3s and one Helm chart keep rollout logic shared. DEV economizes on replicas. PROD duplicates four application workloads for rolling changes, subject to node capacity. Resource requests and limits live in the chart and environment overlays. Check actual values after every rollout. DEV resume exposed CPU throttling and PROD memory headroom is limited.

## Provisioning and security

[Terraform ownership](../infra/terraform/aws/README.md) splits the raw bucket and state bootstrap into separate local states. PROD, CI publisher and DEV pull access use separate remote keys. Recover those owners before planning. The PROD root manages networking, EC2, five ECR repositories, scoped roles, backup storage, telemetry and Scheduler. Cloud-init and scripts bootstrap the OS and K3s. Apply the chart only after private access, secrets, registry and storage checks. The single-node budget makes retained state and external logical backups essential.

Use Ohio (`us-east-2`), `trainee-30260-libraflow-<service>-<purpose>` and [project tags](../infra/terraform/aws/project-tags.json) plus Name. IAM permissions boundaries, separate push and pull identities, IMDSv2, constrained exporter access, [NetworkPolicies](../helm/libraflow/templates/network-policies.yaml) and the signed release guard limit access. The node uses narrowly scoped S3 backup writes and verification reads. Jenkins cannot read PROD Secret values. PROD protects K3s Secrets at rest. DEV lacks that protection. Keep administrative material, signing keys, DB passwords, tfvars, state, tokens and kubeconfigs outside Git.

[Security review](security-verification.md) and #660760 found no high or critical findings on the five application images. PostgreSQL 17.12 and MongoDB 8.0.40 bundle `gosu` built with vulnerable Go stdlib 1.24.6 (CVE-2025-68121). No implicated TLS session-resumption path was identified in the identity-switching helper. This is an applicability assessment only. Neither image was upgraded. The instructor verbally accepted this residual risk for submission, as reported by the owner. See [security response](06-runbook.md#security-response) for the remaining high findings.

## Delivery contract

Use a task or Story branch, reference Redmine, review the PR and merge to main. [Jenkins polling](../jenkins/poll_main.py) checks first-parent merges every five minutes. Only qualifying net runtime changes to Frontend, User, Book, Loan or Notification enqueue `libraflow-main-ci`. Tests alone, the separate exporter, Databricks, evidence, docs and infrastructure are outside the trigger. A direct push or a merge without the required parent structure can miss the gate.

[Pipeline](../Jenkinsfile) → tracked secret scan → tests and configuration → affected builds → Trivy gate → immutable ECR publication → complete five-digest manifest → DEV access, rollout and business smoke → signed human approval → private PROD guard and verification. Unchanged components retain known digests. This limits build time while making the release a complete set. The prior verified set and release receipts enable guarded rollback. A recovered failed candidate still fails Jenkins.

**Dec 24 baseline.** See [build #45 and Helm revision 42](09-release-declaration.md#what-is-running) for the current approved digests.

**Dec 23 history.** [Build 40](https://redmine.bjitgroup.com/issues/660743#change-1740392), commit `44e1a97`, protected Helm revision 37. All five digests matched nine PROD replicas in the Dec 23 readback. The five application trees were unchanged through `6bf8ace`. Build 41 did not promote. Build 42 failed two exporter tests at Tests and configuration. [PR 59](https://github.com/talhasifat/libraflow/pull/59) corrected the task-values mock. All 25 exporter tests passed locally. The [handover](https://github.com/talhasifat/libraflow/pull/60) and [README](https://github.com/talhasifat/libraflow/pull/61) merges do not certify a newer deployed release.

## Monitoring and service level

Frontend uses `/`. APIs distinguish `/health/live` and `/health/ready`. [WSL monitoring](../monitoring/README.md) combines Prometheus, Blackbox, Node Exporter, Grafana and private gateways. DEV Fluent Bit and Loki provide local logs. PROD forwards filtered application and K3s logs to six seven-day CloudWatch groups. CloudWatch Agent supplies host memory and disk data. Grafana email depends on the workstation and private forwards.

On EC2 the [minute collector](../monitoring/prod/readiness.py) publishes `LibraFlow/Host` readiness, latency, heartbeat and dependency signals. CloudWatch evaluates 15 status/readiness alarms plus two resource alarms and sends ALARM and OK transitions through SNS. This path survives loss of WSL. The collector shares the PROD failure domain, so AWS EC2 status and absent heartbeat matter. These are node-local probes, with no measurement of browser or office network latency.

The instructor confirmed **08:00–17:00 Asia/Dhaka** for Dec 22 acceptance. [Sample rules and all five p95 values](06-runbook.md#office-hours-slo) give 100% across 2,700 probes, with every p95 below 500 ms. The longer export is supplementary. Keep the SLO, alarm calendar and EC2 hours separate.

## Backup, power and recovery

[Scheduler](../infra/terraform/aws/prod/schedule.tf) runs EC2 09:00–18:30 Dhaka on Dec 23, 24, 28 and 29. The installed systemd timer uses 09:15, 14:00 and 18:15. The #660760 timer merged in PR #64 matches PROD. Check [the installation gate](07-recovery.md#backup-and-shutdown) before installing anything.

The [collector](../scripts/prod-backup.py) seals eight artifacts, writes encrypted versioned S3 objects and checks the returned bytes. Expiration is disabled. The 30-minute RTO and six-hour RPO are proposed objectives. No continuous six-hour coverage exists. [Measured drills](07-recovery.md#recovery-tests) cover database recovery and a stateless pod fault. The [revised scope](adr/0029-rebuild-scope.md) retains a replacement plan without destroying PROD.

## Business data

The [Kubernetes CronJob](../helm/libraflow/templates/loan-export.yaml) runs at 10:30 Dhaka Monday–Friday when available, forbids concurrency and catches up closed dates using SQLite. It reads loans with scoped access, omits member identifiers, retains versioned JSONL under `loans/date=YYYY-MM-DD/` and pushes the same bytes to the private Unity Catalog volume `/Volumes/workspace/default/libraflow_checkpoint1`. The exporter triggers job `1027691409186832`. Free Edition needs this external transfer. A query by updated time over current rows cannot reconstruct all earlier versions. Preserve the checkpoint and immutable history for replay.

[Validation](../infra/databricks/validate-daily-loan-export.py) checks the delivered file. [Bronze and Silver](../infra/databricks/libraflow-bronze-silver.py) preserve raw changes and merge by loan ID only for newer updates. [Gold](../infra/databricks/libraflow-silver-gold.py) counts distinct loans by local borrowing and return date. A day without events can have no row. Successful tasks refresh the AI/BI dashboard from `workspace.default.loans_gold_daily`. The quality gates protect publication. Job failures notify the configured recipient. The [replay procedure](06-runbook.md#reporting-operations) preserves immutable S3 inputs and isolates rebuild writes.
