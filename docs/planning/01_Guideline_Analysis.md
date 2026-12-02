# Requirements & guideline analysis

Planning baseline and engineering constraints

**Version 1.0 | Week 1 · Day 2 | Redmine #659106 | For review**

## 1. Purpose and baseline

LibraFlow is a library management microservices application selected for the BJIT production systems engineering engagement. The aim is to operationalize the existing product, not add application features. The user reports that the application runs locally at http://127.0.0.1:5173, all four services are ready, librarian login works and eight demo books are present. PostgreSQL (host port 15432), MongoDB and RabbitMQ currently run in Docker. Actual service inventory, languages, data ownership and end-to-end workflow evidence remain to be verified. The handbook requires at least four business services plus a UI, service-owned data, at least two storage technologies, direct communication, background processing and more than one programming language.

## 2. Required milestones

| **Date** | **Required outcome** |
| --- | --- |
| 1 Dec | Application selection, private repository with application-only first commit, Redmine setup. |
| 4 Dec | Local application, BRD, WBS, Project Plan, Technical Specification v1, Redmine plan, Databricks account and data path tested. |
| 11 Dec | Reproducible local VM DEV and AWS PROD; every service on Kubernetes; AWS names and tags. |
| 18 Dec | Independent safe release, approval, same image, rollback without downtime, monitoring and alerts. |
| 24 Dec | Backups and proven restore, recovery rehearsal, security, daily data report, cost and handover documents. |
| 28–30 Dec | Feature freeze (28), final freeze and slides/release declaration (29), handover and destruction evidence (30). |

## 3. Fixed AWS constraints

One chosen/authorized region and assigned network range; one t3a.medium EC2 instance, gp3 storage up to 30 GB; no NAT Gateway, Elastic IP or AWS load balancer. Create resources from code only. Stop EC2 daily, restart automatically, check costs twice weekly, use seven-day log retention and destroy resources at handover. Actual region, CIDR, budget and trainee ID are not yet confirmed.

Apply Name, Owner, Project, Environment and CostCenter tags per AWS guideline; name prefix trainee-\<id\>-; Environment=prod for AWS resources; IAM roles require the BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY permissions boundary.

## 4. Engineering and documentation standards

| **Area** | **Required practice** |
| --- | --- |
| Redmine | Epic per week → Story → Task; each task ≤8 hours; assign owner, start/due dates and estimate. One or two active tasks; log actual time and AI-contributed hours; attach evidence before closing. |
| Git | One private repository; lead collaborator; application-only initial commit; refs #ticket in every commit; never rewrite pushed history or commit secrets. |
| Design | Document requirements, architecture, tool alternatives, risks, costs, milestones and standards. Each ADR: problem, options, decision, why, consequences. |
| Data engineering | Daily incremental export → private raw S3 and direct Files API upload → Unity Catalog volume → Bronze/Silver/Gold → dashboard. Validate, alert, safe rerun/backfill and rebuild; test full path in Week 1. |
| Evidence | Show working results at each checkpoint; include links in a short Redmine evidence page. Report blockers early, including what was tried. |
| Integrity | Individual work; AI assistance allowed only if explainable; record actual AI contribution; cite public examples. |

## 5. Selected approach and open decisions

Architecture v1.3 proposes Terraform and Bash, local Jenkins, K3s and Kustomize in both environments, separate ECR DEV and PROD repositories, CloudWatch/SNS, SSM Parameter Store, S3 and Databricks. Helm application deployment, Ansible, cloud-init configuration, CloudTrail and GitHub Actions are excluded. These are design selections, not deployed results.

Open: trainer approval of WSL2 as DEV VM, actual AWS region/CIDR/budget, IAM/SSM bootstrap permissions, trusted TLS, ECR token renewal, per-job AWS role isolation, two-replica capacity, database ownership, source schema and data path feasibility. The previous mini-project handbook has not been provided; no standards are inferred from it.

### Source references

Official BJIT YSD6 DevOps Final Project Handbook; Redmine Guideline; AWS Guideline; Data Engineering Guideline; Deliverables and Timeline (December 2026). Handbook §§2–7 and 10; Redmine pp.1–2; AWS pp.1–2; Data Engineering pp.1–2; Timeline pp.1–4. Architecture v1.3 and user-reported local baseline.
