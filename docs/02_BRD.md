# Business Requirements Document (BRD)

**Version 1.0 | 4 December 2026 | Document 1 | Historical planning baseline**

> Dec 23 cross-reference only. Original scope, estimates and dates remain below. Use the [checkpoint review](checkpoint-04.md) for implemented controls, the instructor-confirmed SLO and measured limits.

**Project:** LibraFlow | **Engineer:** Talha Hossain SIfat | **Trainee ID:** 30260  
**Revision:** 04 December 2026 | **Timezone:** Asia/Dhaka | **Status:** Revised for review; lead approval pending.  
**Redmine:** #659108 (previous BRD submitted; this revision is not yet submitted)

## 1. Business context

The engagement is to take the existing LibraFlow application from a developer environment to a secure, repeatable and supportable production platform. The client needs reliable access, safe changes, visible health, recoverable business data and daily reporting at a controlled cost. LibraFlow is the approved Library Management application (user-reported). The existing application supports member registration, catalog, borrowing, inventory, returns and notifications. Librarian sign-in and admin endpoints were also verified locally.

## 2. Stakeholders and scope

| Stakeholder | Responsibility |
|---|---|
| Client / engineering lead | Confirm requirements, approve milestones and releases, review evidence |
| DevOps engineer | Design, provision, automate, secure, test, document and hand over |
| Members | Browse the catalog, borrow and return books through authorized application access |
| Librarians | Use authorized administration functions and view aggregate daily reports |

**In scope:** local DEV and AWS PROD, infrastructure as code, containers and Kubernetes, release automation, security, observability, recovery, daily business analytics, cost governance and handover documentation.

**Out of scope:** new application features (except required eligibility or reliability fixes); paid external services, domains or certificates; additional servers or prohibited AWS resources; claims of multi-node availability.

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
| BR-08 | The client can open a trusted daily report | Daily loan borrow/return counts, dashboard, automatic job history, quality failure email, safe rerun and rebuild from raw | CP4; feasibility CP1 |
| BR-09 | The client understands and controls cost | Cost Explorer evidence, monthly estimate, automated shutdown and cleanup | CP4 / handover |
| BR-10 | The client can operate independently | Final spec, runbooks, recovery and cost reports, ADRs and release declaration | CP4 / final freeze |

## 4. Nonfunctional requirements

- Availability: establish service hours and SLO with the lead. Target zero downtime for stateless rolling releases and rollback; prove under representative load. Planned nightly shutdown and single-node outages are distinct from release downtime.
- Capacity: two PROD replicas per stateless service (workers only if concurrency-safe); validate CPU, memory, disk and surge headroom against the permitted node.
- Recovery: proposed RPO <=6 h and RTO <=30 min, not contractual or measured until agreed and tested. Backup before shutdown; verify actual gaps and restore completeness.
- Security: least privilege; controlled TLS access; no public administrative or database ports; private raw data; mask personal information in reports.
- Maintainability: documented versioning, reproducible provisioning, clear release and rollback procedures, evidence linked to tickets.

## 5. Daily business report

Initial scope: one loan record per business loan, using borrow and return timestamps for counts in Asia/Dhaka. A returned loan is not a second loan row. Reports show totals, not personal information. Active/overdue loans and popular books are optional after their fields and business definitions are verified. Missing/invalid records must not silently update the last valid report.

## 6. Constraints and dependencies

AWS access is available; assigned region, network range, budget and specific permissions still need confirmation before provisioning. The local eight-container inventory and workflows are known. Verify remaining service ownership, routes and versions from source. The engineer must obtain lead agreement on SLO/TLS and report any access or capacity blocker early. Databricks Free Edition quotas and the mandatory Week 1 data path test constrain analytics design.

## 7. Approval

Checkpoint 1 is due 4 December 2026. Acceptance of this BRD requires engineering lead review. The previous BRD submission (#659108) is recorded. The revised document is ready for review; lead approval is unconfirmed. Local application and direct Databricks tests passed according to the engineer; S3 retention and job execution are outstanding. Kubernetes and later acceptance tests are planned.

**Traceability:** BR-01 through BR-10 map to handbook must-haves 1–10. See [Guidelines](01_Guidelines_Analysis.md), [Project Plan](03_Project_Plan.md) and [Technical Specification](05_Technical_Specification_v1.md). Sources: H §§1,3–5; A §§2–5; D §§1–6; T §5.
