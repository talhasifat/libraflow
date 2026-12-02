# Business Requirements Document

Production readiness for LibraFlow

**Version 1.0 | Week 1 · Day 2 | Redmine #659108 | For review**

## 1. Business context

The client needs a library management application that can be operated safely beyond the developer workstation. The engagement converts a working application into a reproducible, secure, observable and recoverable service with controlled release automation and a daily business report. New product features are outside the scored scope.

## 2. Stakeholders and scope

| **Stakeholder** | **Interest** |
| --- | --- |
| Client / engineering lead | Approves application and milestones; validates acceptance evidence. |
| DevOps engineer | Owns design, implementation, operation, evidence and handover. |
| Librarian / application users | Reliable access to existing library workflows; confirmed librarian login and catalog. |

### In scope

Existing frontend and four backend services; DEV and PROD Kubernetes environments; application container delivery, infrastructure as code, secure configuration, health monitoring, backups and recovery, daily reporting, cost control and operator documentation.

### Out of scope

New business features, multi-node or multi-region production, paid external services, managed database services, Elastic IP, NAT Gateway and AWS load balancer. Full enterprise availability is not feasible on one server.

## 3. Current application baseline

| **Item** | **Reported status** |
| --- | --- |
| Local frontend | http://127.0.0.1:5173 |
| Backend | Four services ready; names/languages TBD |
| Data dependencies | PostgreSQL (host 15432), MongoDB, RabbitMQ in Docker |
| Verified by user | Librarian login works; catalog has eight demo books |
| Still to document | Service ownership, business workflows, communication and background processing; collect evidence. |

Candidate analytics: books borrowed/returned, active and overdue loans, utilization and trends. These are proposed report measures; actual available records and fields must be confirmed from the application schema.

## 4. Business requirements and acceptance criteria

The following identifiers are local planning identifiers mapped to the handbook’s ten client must-haves, not official Redmine requirement IDs.

| **ID / requirement** | **Acceptance evidence** | **Due** |
| --- | --- | --- |
| BR-01 Two environments | Local VM DEV and AWS PROD working; demonstrate existing business workflows. | 11 Dec |
| BR-02 Reproducibility | Destroy/rebuild from Terraform and scripts; repeatable DEV setup. | 11 Dec |
| BR-03 Kubernetes | All app services on K3s; demonstrate pods, services and persistent data. | 11 Dec |
| BR-04 Safe releases | One changed service only; tests/scans, DEV pass, approval, identical PROD digest; prove rollback without downtime. | 18 Dec |
| BR-05 Visibility | Each service health visible, alert delivered and agreed service level measured. | 18 Dec |
| BR-06 Recovery | Backup and restore both databases; broker recovery; failure rehearsals and measured RTO/RPO. | 24 Dec |
| BR-07 Security | No embedded secrets; least privilege, access restrictions and network evidence. | 24 Dec |
| BR-08 Reporting | Daily export/raw retention, quality checks, report, failed-run email, idempotent rerun and rebuild. | 24 Dec |
| BR-09 Cost | Tagged resources, cost checks, scheduled runtime, actual and projected monthly costs. | 24 Dec |
| BR-10 Handover | Runbooks, recovery tests, cost report, final spec and ADRs enable rebuild and operations. | 24 Dec |

## 5. Non-functional targets (proposed)

99% availability during agreed operating hours; p95 API latency below 500 ms under agreed demo load; alert within five minutes; recovery target 30 minutes; recovery point target 24 hours of active operation with successful daily backups. Targets require trainer agreement and measurement. Mandatory shutdown and single-node failures are explicit limitations; no 24/7 SLA is claimed.

## 6. Constraints, assumptions and dependencies

| **Topic** | **Requirement / assumption** |
| --- | --- |
| AWS capacity | One t3a.medium, up to 30 GB gp3, one region; no EIP, NAT gateway or AWS load balancer. |
| Cost | Use only assigned AWS access and budget. Actual approved amount, region and CIDR TBD. |
| Security | SSM access; Parameter Store SecureString; no public database/API-server/SSH access; trusted TLS approach TBD. |
| Delivery | Single Jenkins pipeline; approval is the only manual release step; identical tested image promoted from DEV ECR to PROD ECR. |
| Data ownership | Confirm isolated credentials and logical ownership for each business service; do not assume cross-database access is allowed. |
| Platform | WSL2 DEV pending approval; PROD two stateless replicas is a target contingent on safe scaling and resource tests. |
| Business reporting | Confirm data source and fields; test end-to-end Databricks path by 4 Dec; retain raw data and mask personal data before silver. |

## 7. Acceptance and change control

The engineering lead evaluates the project at the four checkpoint dates and final handover. A requirement is accepted only when working evidence is available. Changes in scope, architecture or targets should be tracked in Redmine, updated in the technical specification and recorded in ADRs where material. Report blockers early and revise plans transparently.

### Outstanding baseline evidence

Capture frontend/login/catalog screenshots, service startup logs, dependency status, service inventory and core workflow tests. Verify the first Git commit contains only application code. No screenshots or test output were supplied for this submission; the local baseline is user-reported.

### Source references

Official BJIT YSD6 DevOps Final Project Handbook; Redmine Guideline; AWS Guideline; Data Engineering Guideline; Deliverables and Timeline (December 2026). Handbook §§1, 3–5, 7–9; Timeline p.3; AWS pp.1–2; Data Engineering pp.1–2. User-reported local application results and Architecture v1.3.
