<h1 align="center">LibraFlow</h1>

<p align="center"><strong>Library lending, from a reader’s first search to the daily circulation report.</strong></p>

<p align="center">
  <img src="docs/assets/readme/stack.svg" width="740" alt="K3s, AWS, Terraform, Jenkins, Grafana and Databricks">
</p>

[![LibraFlow home page with catalog search by title, author or ISBN](docs/assets/readme/library.png)](docs/assets/readme/library.png)

LibraFlow gives readers a place to find, borrow and return books. Librarians can see which copies are out, follow up on overdue loans and check daily circulation without counting transactions by hand. The same five application components run on a local Kubernetes VM and on AWS.

**Contents** · [Features](#features) · [Quick start](#quick-start) · [Architecture](#architecture) · [Delivery](#delivery)<br>
**Operations** · [Monitoring](#monitoring) · [Reporting](#reporting) · [Recovery](#recovery) · [Security](#security) · [Cost and status](#cost-and-status) · [Handover](#handover)

## Features

| Reader | Librarian |
| --- | --- |
| Search the catalog by title, author or ISBN | Add and edit books and manage inventory |
| Borrow an available copy and return it from My loans | Review members, open loans and overdue items |
| Track due dates and read in-app notifications | Compare daily totals with authorized dashboard access |

Loan changes and outgoing events share a PostgreSQL transaction. An outbox publisher forwards events to RabbitMQ. The notification service deduplicates deliveries by event ID.

## Quick start

Use **Node.js 22.12 or newer** and **Docker with the Compose plugin**. Run these commands from the repository root in a fresh clone. The local stack requires no AWS or Databricks credentials.

```sh
node scripts/configure-compose.mjs
docker compose up --build --wait
docker compose ps
docker compose exec book-service node src/seed.js
```

Open [LibraFlow on localhost](http://127.0.0.1:8080/), register a member, search for *The Atlas of Quiet Places*, borrow a copy and return it from **My loans**. The optional seed command provides eight sample titles.

The [configuration script](scripts/configure-compose.mjs) creates a private, Git-ignored `.env` and preserves existing settings. Keep it with the database volumes. Change `LIBRAFLOW_WEB_PORT` there if port 8080 is occupied. Only the frontend publishes a loopback port.

<details>
<summary><strong>Create a local librarian, inspect logs or stop the stack</strong></summary>

Open a shell with `docker compose exec user-service sh`. Inside the container, enter a 12–72 character password at the prompt.

```sh
printf 'Librarian password: '
read -rs librarian_password
printf '\n'
LIBRARIAN_NAME='Local Librarian' LIBRARIAN_EMAIL='librarian@example.test' \
  LIBRARIAN_PASSWORD="$librarian_password" node src/bootstrap.js
unset librarian_password
exit
```

Back in the repository, `docker compose logs --tail=50` shows recent logs. Use `docker compose down` to stop the local stack and retain named volumes.

</details>

## Architecture

Traefik routes requests to NGINX, which serves React and proxies four APIs. DEV and PROD share a [Helm chart](helm/libraflow) with environment-specific values, rolling deployments, health probes and Prisma and Alembic migrations.

| Scope | Implementation |
| --- | --- |
| Web | [React, Vite and Tailwind CSS](frontend) served by NGINX |
| Identity and catalog | [User](services/user-service) uses Express, Prisma and PostgreSQL. [Book](services/book-service) uses Express, Mongoose and MongoDB. |
| Circulation and events | [Loan](services/loan-service) uses FastAPI, SQLAlchemy, Alembic and PostgreSQL. [Notification](services/notification-service) consumes RabbitMQ events and stores notifications in MongoDB. |
| DEV | [Vagrant](vagrantfile) provisions an Ubuntu VM on VirtualBox. K3s hosts the DEV release. Jenkins runs as a systemd service on the VM. |
| PROD | A single EC2 host in Ohio runs K3s with EBS-backed storage. PostgreSQL, MongoDB and RabbitMQ each run as a StatefulSet. The exporter retains a separate checkpoint volume. |
| Operations | WSL and Docker Desktop host the local monitoring stack. The PROD collector reports to AWS independently. |

[Terraform](infra/terraform/aws) separates the raw bucket, state bootstrap, PROD infrastructure, CI publisher and DEV registry reader into five roots. PROD includes the VPC, security group, instance role, ECR repositories, backup storage, alarms and power schedules.

[![LibraFlow v4.1 showing DEV and PROD, Jenkins, CloudWatch, backups and Databricks](docs/architecture/LibraFlow_Architecture_v4.1.drawio.png)](docs/architecture/LibraFlow_Architecture_v4.1.drawio.png)

[Editable Draw.io source](docs/architecture/LibraFlow_Architecture_v4.1.drawio) | [Technical specification](docs/04-technical-specification.md) | [Decision records](docs/adr/README.md) | [Checkpoint 4 review](docs/checkpoint-04.md)

## Delivery

The [Jenkins poller](jenkins/poll_main.py) checks `main` every five minutes when enabled. Use **Create a merge commit** for application PRs. Only two-parent merges with a net runtime change to the frontend or four APIs qualify, including dependencies, Dockerfiles and migrations.

Direct pushes, squash and rebase merges are excluded. Documentation, tests, infrastructure, exporter or Databricks changes alone do not queue a build. Authorized manual builds remain available.

```mermaid
flowchart LR
    A["App merge"] --> B["Tests and Trivy"]
    B --> C["ECR digests"]
    C --> D["DEV smoke test"]
    D --> E{"Human approval"}
    E -->|Approved| F["PROD via SSM"]
    E -->|Declined| G["Stop"]
```

The [pipeline](Jenkinsfile) scans source for secrets, tests affected components and checks candidate images before publishing to Amazon ECR. A [release manifest](docs/release-manifest.md) pins all five digests. Before PROD deployment through Systems Manager (SSM), Jenkins checks approval, release identity, host health and time remaining before shutdown. Failed deployment checks can trigger rollback.

[![Jenkins Stage View for builds 38 through 42, including DEV smoke, manual PROD approval and deployment](docs/assets/readme/jenkins.png)](docs/assets/readme/jenkins.png)

*December 22 history. Build 40 completed the approval and PROD stages. Build 42 failed at tests and configuration before deployment.*

## Monitoring

**Workstation.** Prometheus and Blackbox Exporter probe DEV and PROD through private gateways. The PROD path uses an AWS Systems Manager tunnel. Grafana combines Prometheus metrics, DEV logs from Fluent Bit and Loki, and PROD logs from CloudWatch. The stack provisions a [15-panel dashboard](monitoring/grafana/dashboards/libraflow-dashboard.json) and three alert rules for service failure, latency and availability.

[![Grafana showing ten DEV and PROD readiness series and probe latency over one hour](docs/assets/readme/grafana.png)](docs/assets/readme/grafana.png)

*December 17, one hour across both environments. This view cannot establish the final office-hours SLO.*

**Independent PROD alerts.** A [systemd collector](monitoring/prod/readiness.py) checks every minute, including application readiness, ingress, the K3s API and replicas. CloudWatch evaluates 15 readiness alarms and two host alarms. SNS sends email independently of the workstation and its tunnels.

<details>
<summary><strong>Inspect the December 21 CloudWatch alarm snapshot</strong></summary>

This saved view comes from AWS `DescribeAlarms`. All 17 alarms showed OK at the capture time. The final column lists the enabled SNS actions.

[![CloudWatch alarm state and SNS action snapshot for 17 PROD alarms on December 21](docs/assets/readme/cloudwatch.png)](docs/assets/readme/cloudwatch.png)

</details>

## Reporting

At **10:30 Asia/Dhaka on scheduled weekdays**, the [loan exporter](services/loan-export) processes closed dates from a read-only PostgreSQL snapshot. It omits member IDs, retains versioned JSONL in S3 and verifies the copy uploaded to a Unity Catalog volume. The exporter then starts the four-task Databricks job.

```mermaid
flowchart LR
    A["Validate file"] --> B["Bronze and Silver"]
    B --> C["Gold daily totals"]
    C --> D["Refresh dashboard"]
    A -.->|Failure| E["Email alert"]
    B -.->|Failure| E
    C -.->|Failure| E
    D -.->|Failure| E
```

Bronze retains source records. Silver merges on the loan ID and accepts newer updates. Gold counts distinct loans by borrowing and return date in Dhaka time. A book borrowed Monday and returned Wednesday contributes to Monday’s borrows and Wednesday’s returns. A failed upstream check blocks the dashboard refresh. The job sends email on failure.

### LibraFlow — Library Business Intelligence

The December 24 Gold refresh at **10:31:16 Asia/Dhaka** shows **19 borrows and 12 returns** on seven dates from December 4 through 23, 2026. Net lending was **+7** (borrows minus returns). December 10 was the busiest day, with 10 borrows and 4 returns.

[![Databricks dashboard with an event date filter, four KPIs, daily borrowing and return bars, and a seven-row summary table](docs/assets/readme/databricks.png)](docs/assets/readme/databricks.png)

The date filter applies to the cards, chart and daily summary. Only dates with recorded activity appear. The refresh time shows when Gold was updated. The latest event in this snapshot was December 23.

[View the AI/BI dashboard definition](docs/assets/readme/libraflow-business-intelligence.lvdash.json) · [December 14 reconciliation](evidence/660756/README.md) · [Historical replay procedure](infra/databricks/README.md)

## Recovery

| Failure | Recovery path and verified scope |
| --- | --- |
| Failed release | [DEV](docs/dev-deployment.md) and [PROD](docs/prod-deployment.md) have separate rollback controls. Application rollback does not restore database contents. |
| Lost pod | In the December 21 [Book Service drill](docs/backup-recovery.md), the replacement became Ready in **10.98 seconds**. One of 103 catalog probes returned HTTP 502. |
| Lost data | The [backup timer](infra/k3s/libraflow-backup.timer) invokes a collector that seals logical backups, uploads to versioned S3 and verifies the stored bytes. The December 21 isolated restore took **17.12 seconds**. It excluded application startup and queued message bodies. |

The [recovery runbook](docs/07-recovery.md) covers PostgreSQL, MongoDB, RabbitMQ definitions and the exporter’s SQLite checkpoint. Confirm the latest verified receipt before maintenance.

## Security

- The office ingress allowlist restricts HTTP access. **Office traffic lacks TLS protection.** Administrative access uses Systems Manager and a restricted deployment guard.
- Separate IAM roles, IMDSv2, namespace RBAC and NetworkPolicies limit access. Keep secrets and deployment authority records outside Git. The Databricks credential uses Parameter Store SecureString.
- The [December 21 security review](docs/security-verification.md) verified the five application image gates. Separate scans found critical findings in PostgreSQL and MongoDB images and high findings in supporting images. The instructor accepted the database helper risk for project submission. Remediation remains open.

## Cost and status

The [release cost update](docs/09-release-declaration.md#cost-and-operating-limits) records **$7.41** estimated through Dec 23 UTC. December projects at **$10.05** against $10 using the [cost model](docs/08-cost-report.md).

| Handover item | Position on 23 December 2026 |
|---|---|
| Power and backups | Remaining EC2 days run 09:00 to 18:30 Dhaka. PROD backups are set for 09:15, 14:00 and 18:15. [Verify the timer checksum](docs/07-recovery.md#backup-and-shutdown) before installation. |
| Availability | [Office-hours SLO](docs/06-runbook.md#office-hours-slo) passed 2,700/2,700 on Dec 22. The longer window remains supplementary. |
| Resilience | The single node is a failure domain. Full-service RTO and continuous six-hour RPO remain unproven. |
| Release | [v1.0.0 declaration](docs/09-release-declaration.md). Jenkins #45 promoted the five applications to Helm revision 42. The timed host rebuild and holiday shutdown proof remain outstanding. |

## Handover

Start with the [infrastructure prerequisites](docs/660719-aws-foundation.md) and [rebuild runbook](docs/06-runbook.md). A full rebuild requires protected state, approved environment inputs, authorized credentials, retained data and the selected release manifest.

| Repository path | Operator reference |
| --- | --- |
| [`frontend/`](frontend) · [`services/`](services) · [`compose.yaml`](compose.yaml) | Browser application, four APIs, exporter and local stack |
| [`helm/libraflow/`](helm/libraflow) · [`infra/k3s/`](infra/k3s) | Shared deployment chart, environment values and node installers |
| [`infra/terraform/aws/`](infra/terraform/aws) | [Infrastructure ownership and state](infra/terraform/aws/README.md) |
| [`jenkins/`](jenkins) · [`Jenkinsfile`](Jenkinsfile) | [Bootstrap, publishing and deployment approvals](jenkins/README.md) |
| [`monitoring/`](monitoring) | [Dashboard regeneration, tunnels and alert setup](monitoring/README.md) |
| [`scripts/`](scripts) · [`infra/databricks/`](infra/databricks) | [Backup verification](docs/07-recovery.md) and [daily export operations](docs/loan-export.md) |
| [`docs/`](docs) · [`evidence/`](evidence) | [Architecture decisions](docs/adr), runbooks and dated verification records |
