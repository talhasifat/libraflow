# Project Plan

20-working-day delivery roadmap

**Version 1.0 | Week 1 · Day 2 | Redmine #659110 | For review**

## 1. Objectives and delivery approach

Deliver the ten client must-haves across four checkpoints, then freeze, present and destroy all AWS resources. Use the agreed Architecture v1.3 as a planning baseline; validate assumptions before implementation. Redmine Epic #658901 and Story #659105 already exist; task IDs #659106, #659108 and #659110 are the Day 2 planning tasks.

## 2. Milestones and schedule

| **Working dates** | **Planned result / gate** |
| --- | --- |
| 1 Dec (D1) | Kickoff: selection, private repo, lead collaborator and Redmine reported complete. |
| 2 Dec (D2) | Guideline analysis, BRD, project plan/WBS, architecture diagrams and local baseline evidence. |
| 3–4 Dec (D3–4) | Technical Specification v1, remaining ADRs, Databricks feasibility (full path), Redmine plan and evidence; CP1 on 4 Dec. |
| 7–11 Dec (D5–9) | DEV VM, image build, Terraform AWS, K3s/Kustomize, storage, secure access, rebuild and CP2. |
| 14–15, 17–18 Dec (D10–13) | Independent CI/CD, image promotion, approval, rollback, monitoring, alerts and SLO; CP3 on 18 Dec. |
| 21–24 Dec (D14–17) | Recovery, security, reporting, cost and handover docs; CP4 on 24 Dec. |
| 28–30 Dec (D18–20) | Feature freeze 28; final freeze, release and slides 29; live presentation, destroy and reflection 30. |

Non-working dates: weekends, 16 Dec (Victory Day) and 25 Dec (Christmas). Schedule AWS shutdown before these dates. WBS is a separate companion document; estimates there are proposed, not logged time.

## 3. Dependencies and critical path

Confirm DEV VM acceptance, AWS permissions and data feasibility → reproducible infrastructure and Kubernetes → secure image delivery → independent safe release and monitoring → backup/restore, data quality and operational handover. Start risk tests early rather than defer Databricks, IAM or capacity until the final week.

## 4. Architecture and engineering strategy

One local Ubuntu DEV environment (WSL2 subject to approval), Jenkins outside the K3s cluster, and one AWS EC2 K3s PROD node. Terraform provisions AWS; versioned Bash via SSM configures the instance. Use Docker, Trivy, Kustomize, Traefik, ClusterIP, StatefulSets and PVCs; PostgreSQL, MongoDB and RabbitMQ inside both clusters. One replica per DEV stateless service; two per PROD stateless service only after capacity and correctness tests. Data dependencies remain single replicas.

Pipeline: poll main → detect affected components → tests → build once → scan → push DEV ECR → deploy DEV by digest → smoke tests and record pass → authorized approval → copy exact digest to PROD ECR → deploy through SSM → verify or restore prior successful configuration. Renew registry credentials independently. Three private S3 buckets: Terraform state, backups and retained raw analytics. CloudWatch/SNS, Parameter Store, EventBridge/Lambda and Databricks complete the design.

## 5. Risk register and mitigation

| **Risk** | **Priority / response** |
| --- | --- |
| 4 GiB capacity / disk | High: measure baseline; tune memory; scale individually; leave rolling-update and backup headroom. |
| Single node / local Jenkins | High: no HA claim; IaC and S3 restores; Jenkins outside cluster; PROD jobs independent. |
| ECR credentials / promotion | High: refresh on startup and periodically; verify digest; protect rollback images. |
| Data isolation / consistency | High: service-specific credentials; test multi-replica consumers, database dumps and RabbitMQ recovery. |
| IAM / SSM / TLS | High: validate permissions/agent; restrict IMDS and public access; approve secure TLS. |
| Data path / free quotas | High: full test by CP1; small scheduled export, raw retention, safe reruns and failure alerts. |
| Cost / scheduling | Medium: limit metrics/logs/images; no overlapping heavy jobs; automated shutdown and check costs. |
| Pipeline / WSL2 | Medium: small reusable scripts, targeted deployments; trainer approval and VM fallback. |

## 6. Cost and resource management

Illustrative planning estimate, not an approved budget or live AWS quote: 16 operating days × 8 hours × $0.0376/h = $4.81 EC2; public IPv4 × $0.005/h = $0.64; 30 GB gp3 × $0.08/GB-month = $2.40; $6 reserve for ECR, S3, monitoring, requests and other supporting usage. Approximate total $13.85 before taxes, credits and unexpected usage. Prior discussion proposed a $15–20 envelope; actual budget and rates are TBD and must be checked for the assigned region.

Stop EC2 daily; retain seven-day logs; monitor CPU-credit usage, disk usage, ECR retention and S3 versions; check Cost Explorer at least twice weekly; reconcile actual and monthly projected costs. Use project tags and the required IAM boundary. Destroy billable resources at handover and retain proof.

## 7. Daily reporting and evidence

| **Activity** | **Control** |
| --- | --- |
| Start of day | Update task plan and blockers; one or two tasks in progress. |
| During | Track decisions, evidence, commits with refs #ID; report blockers as BLOCKED: with attempts. |
| End | Push changes, log real task hours and AI contribution, update percentages, attach evidence and close verified work only. |
| Checkpoints | Short Redmine evidence page linking commits, tests and screenshots; live demonstration. |
| Freeze | 28 Dec feature freeze; 29 Dec final tag/declaration and up to 8 slides; 30 Dec handover and destroy. |

## 8. Day 2 submission status

Draft guideline analysis, BRD, Project Plan and WBS prepared for user review. Existing Architecture v1.3 and Jenkins flow are design evidence. No AWS provisioning, CI/CD implementation, Databricks integration or restore tests are claimed. Review and attach evidence before changing ticket status. Technical Specification v1 and full data-path test remain upcoming priorities.

### References and companion files

Official BJIT YSD6 DevOps Final Project Handbook; Redmine Guideline; AWS Guideline; Data Engineering Guideline; Deliverables and Timeline (December 2026). Architecture v1.3 Draw.io (two pages), WBS v1.0, BRD v1.0, and guideline analysis v1.0. Actual issue dates and hours must be reconciled in Redmine.

### Architecture design artifacts

[Editable architecture and Jenkins flow (Draw.io)](LibraFlow_Architecture_v1.3.drawio)

![Proposed system architecture v1.3](LibraFlow_Architecture_v1.3_preview.png)

![Proposed Jenkins pipeline v1.3](LibraFlow_Jenkins_Flow_v1.3_preview.png)
