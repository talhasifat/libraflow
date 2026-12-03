# Business Requirements Document (BRD)

**Project:** LibraFlow · **Revision:** 03 December 2026 · **Status:** Draft for review\
**Redmine:** #659108 (previous BRD submitted; this revision is not yet submitted)

## 1. Business context

The engagement is to take the existing LibraFlow application from a developer environment to a secure, repeatable and supportable production platform. The client needs reliable access, safe changes, visible health, recoverable business data and daily reporting at a controlled cost. Library Management is the working category; verify the approved selection and application functionality before adding domain-specific commitments.

## 2. Stakeholders and scope

| Stakeholder | Responsibility |
|---|---|
| Client / engineering lead | Confirm requirements, approve milestones and releases, review evidence |
| DevOps engineer | Design, provision, automate, secure, test, document and hand over |
| Application users | Use the existing application through authorized public endpoints |

**In scope:** local DEV and AWS PROD, infrastructure as code, containers and Kubernetes, release automation, security, observability, recovery, daily business analytics, cost governance and handover documentation.

**Out of scope:** new application features unless needed to satisfy application eligibility; paid external services, domains or certificates; additional servers or prohibited AWS resources; claims of multi-node availability.

The Day 2 baseline records a user-reported local run at `http://127.0.0.1:5173`, with four backend services ready, a successful librarian login and eight demo books in the catalog. The reported setup used Docker for PostgreSQL (host port `15432`), MongoDB and RabbitMQ. Checkpoint 1 still requires reproducible local execution and workflow evidence.

## 3. Business requirements and acceptance criteria

| ID | Business requirement | Acceptance evidence | Milestone |
|---|---|---|---|
| BR-01 | Users can access the application and changes are tested separately | Live DEV and PROD functional demonstrations | CP2 |
| BR-02 | A new engineer can rebuild both environments | Clean rebuild from repository and instructions, no undocumented manual steps | CP2 |
| BR-03 | Each application service is managed consistently | All required workloads running in Kubernetes, inventory verified | CP2 |
| BR-04 | Changes can be released safely without unrelated service redeployment | One-service change tested and scanned, exact DEV-tested digest deployed after approval; bad release rollback with continuous request test showing no interruption | CP3 |
| BR-05 | The engineer can see and respond to failures | Per-service health, measurable agreed SLO and delivered alert | CP3 |
| BR-06 | Data is recoverable | Successful backups, restore and deliberate failure tests; measured recovery time and data loss | CP4 |
| BR-07 | Data and access are protected | Secrets absent from code/images, restricted access, ingress and internal isolation tests | CP4 |
| BR-08 | The client can open a trusted daily report | Daily job history, dashboard, quality failure email, safe rerun and rebuild from raw | CP4; feasibility CP1 |
| BR-09 | The client understands and controls cost | Cost Explorer evidence, monthly estimate, automated shutdown and cleanup | CP4 / handover |
| BR-10 | The client can operate independently | Final spec, runbooks, recovery and cost reports, ADRs and release declaration | CP4 / final freeze |

## 4. Nonfunctional requirements

- Availability: establish service hours and SLO with the lead. Target zero downtime for stateless rolling releases and rollback; prove under representative load. Planned nightly shutdown and single-node outages are distinct from release downtime.
- Capacity: two PROD replicas per stateless service (workers only if concurrency-safe); validate CPU, memory, disk and surge headroom against the permitted node.
- Recovery: proposed RPO <=6 h and RTO <=30 min, not contractual or measured until agreed and tested. Backup before shutdown; verify actual gaps and restore completeness.
- Security: least privilege; controlled TLS access; no public administrative or database ports; private raw data; mask personal information in reports.
- Maintainability: documented versioning, reproducible provisioning, clear release and rollback procedures, evidence linked to tickets.

## 5. Constraints and dependencies

Confirm the assigned AWS region, network range and budget. Verify the [source-based application inventory](05_Technical_Specification_v1.md#2-application-inventory) and core workflows during the local run. Candidate reporting measures include loans issued and returned, active and overdue loans, and book utilization. Confirm the fields available for export before choosing measures. The engineer must obtain lead agreement on SLO/TLS and report any access or capacity blocker early. Databricks Free Edition quotas and the mandatory Week 1 data path test constrain analytics design.

## 6. Approval

Checkpoint 1 is due 4 December 2026. Acceptance of this BRD requires engineering lead review. The prior submission is recorded, but approval and implementation results are not verified.

**Traceability:** BR-01 through BR-10 map to handbook must-haves 1–10. See [Guidelines](01_Guideline_Analysis.md), [Project Plan](03_Project_Plan.md) and [Technical Specification](05_Technical_Specification_v1.md). Sources: H §§1,3–5; A §§2–5; D §§1–6; T §5.
