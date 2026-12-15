# Architecture Decision Records (ADRs)

**Project:** LibraFlow | **Engineer:** Talha Hossain SIfat | **Trainee ID:** 30260  
**Revision:** 04 December 2026 | **Timezone:** Asia/Dhaka | **Status:** Revised for review; lead approval pending.  
**Baseline:** Architecture v1.7 (revised labels and evidence page; no deployment change).

ADRs 001–015 retain the Dec 3 design decisions. They are selected planning directions, not lead approval or proof of deployment. User choices include two PROD stateless replicas, weekly Wiki, and measured resource sizing. New decisions and evidence below are dated Dec 4.

| ADR | Problem | Options considered | Decision and why | Consequences / validation |
|---|---|---|---|---|
| 001 | Reproducible environments | Manual setup, WSL2, Vagrant VM; manual AWS vs Terraform | Vagrant/VirtualBox for DEV, Terraform for AWS. Meets local VM and code-only requirements. | Pin versions, rebuild both from scratch. Host virtualization capacity TBD. |
| 002 | First boot configuration | Manual SSH, SSM-only bootstrap, Cloud-init + Bash | Cloud-init/Bash first boot; SSM subsequent operations. Automatic initial setup, no separate Cloud-init fee. | Idempotent scripts, no secrets in user data; verify first boot vs systemd restart. |
| 003 | Minimal cloud networking | Private subnet/NAT, multi-AZ/LB, one public subnet | Custom VPC, public subnet, IGW/route, dedicated SG, dynamic public IP. Fits one-node/no-NAT/EIP/LB rules. | Changing IP, TLS and single AZ; verify ingress and egress. |
| 004 | Secure remote operations | Open SSH, SSM Session Manager/Run Command | Session Manager for administration and Run Command for Jenkins, Parameter Store for secrets. Guideline specifies Session Manager and Parameter Store; Run Command is our choice. | Scoped credentials, agent and outbound connectivity required; test permissions and exit status. |
| 005 | Kubernetes distribution | EKS, full kubeadm, K3s | K3s in both environments with Kustomize. Low overhead and same orchestration model. | Self-managed control plane; test resource budget and upgrade/rebuild. |
| 006 | Independent release and registry isolation | Shared backend/frontend repos; per-service shared DEV/PROD; per-service per-environment | One private ECR repository per independently built image; immutable SHA and exact digest. Avoid copy/rebuild, simplify lifecycle and rollback. | Approval gate controls PROD, not repo isolation; retain rollback digests and authenticate both clusters. |
| 007 | Release automation | Separate pipelines, public webhook, local Jenkins with polling | One Jenkinsfile, local Docker/JCasC Jenkins polling GitHub, affected-service test/build/Trivy and SSM deployment. | Local CI unavailable if host offline; handle shared dependencies, failures and serialized deployments. |
| 008 | Zero-downtime release and pod redundancy | One stateless replica with surge; two stateless replicas; multi-node HA | User-selected two PROD stateless replicas, one DEV, rolling surge 1/unavailable 0 and minReadySeconds 10. Worker 2 only if concurrency-safe; stateful 1. | Pod redundancy not node HA. Measure capacity with third pod and jobs; continuous request test and rollback. |
| 009 | Resource settings | Guess per-pod limits vs empirical sizing | Measure local Docker then K3s/EC2 under idle/start/load/rollout/job conditions, size requests/limits with headroom. | Local Docker benchmark reported (605.5 MiB idle); CPU, longer load and K3s measurements pending. Requests/limits not fixed; tune or escalate if not fit. |
| 010 | Least privilege | Public internal services, shared broad AWS role, segmented access | ClusterIP, default-deny NetworkPolicies, RBAC, scoped IAM and secure secrets. | Self-managed K3s workload credentials must be designed/tested; prevent unauthorized IMDS access. |
| 011 | Monitoring | Heavy self-hosted stack vs CloudWatch/SNS | Fluent Bit and lightweight metrics to CloudWatch, SNS; seven-day logs. | Cost and per-service health coverage measured; agree service-hours SLO and alert handling. |
| 012 | Protect persistent data | EBS only, backups on node, S3 off-node | Local-path PVC/EBS plus private S3 logical backups and timed rebuild/restore. | No stateful HA; prove backup completeness and RTO/RPO including broker state and shutdown gap. |
| 013 | Daily reporting | AWS-only ETL, Databricks pulls S3, platform push | Mandatory Databricks Free Edition; incremental raw export to S3 + same file pushed to UC volume, Delta bronze/silver/gold, quality gate, dashboard. | Quotas, scoped role and private token; prove path Week 1, reruns and rebuild by CP4. |
| 014 | Cost and operations | Always-on compute, manual stop, scheduled stop/start | Automated working-day lifecycle; cost checks twice weekly; destroy at handover. | Dynamic IP, startup proof and export/backup coordination required. |
| 015 | Project reporting | Daily Wiki pages vs weekly consolidated Wiki | User-selected weekly Done/Next/Blockers page plus daily task updates and checkpoint evidence. | Preserve past evidence and do not delete ticket history. |

## New decisions and refinements — 04 December 2026

| ADR | Problem | Options considered | Decision and why | Consequences / validation | Status |
|---|---|---|---|---|---|
| 016 | Reproducible small app images | Single-stage/root images; multi-stage/non-root; Alpine vs Debian slim | Five multi-stage non-root images; Alpine frontend/Node.js, Debian slim Python for pinned dependency compatibility | Local health and two concurrent workflows passed; scan/pin final images and reuse in K3s | Implemented locally (reported) |
| 017 | Verify analytics connectivity first | Full S3 + job immediately; direct volume upload first | User chose direct CLI upload first; defer S3 until AWS provisioning approval | One JSONL row, checksum and SQL counts matched. Does not waive full CP1 requirement; exporter/S3/job still pending | Direct test passed; remainder open |
| 018 | Count business activity correctly | Read all databases; start from loans; count rows as events | Use `loans_db.public.loans`; `updated_at` for changed rows; `borrowed_at`/`returned_at` for separate business counts on the same loan | Verify time windows, late returns, dedup and affected-date recalculation; no personal data in reports | Source and one-row test confirmed; production rules proposed |
| 019 | Recover uploads safely | Databricks reads S3; direct dual push; external replay | Save raw S3 first, push same file via Files API, use separate authorized replay access if upload fails | Normal exporter retains only permitted raw-write/token-read access; test checksum, failure and replay | Required design plus proposed recovery method |
| 020 | Track final closure without duplicate Epics | Closure Story under W4; separate fifth Epic | Initial proposal: separate closure Epic. Revised on Dec 4 at user direction: include finalization and handover in W4 as Stories W4-S5 and W4-S6, keeping four Epics | CP4 still due Dec 24; W4 closes after handover on Dec 30; preserve any existing IDs and avoid duplicate issues | User-confirmed plan; lead review/live issue updates pending |

**Change policy:** Update ADR when an important trade-off changes; add date, actual evidence and approval instead of rewriting historical decision context. References: H §5; A §§1–5; D §§1–6; R §§2–8; V; user decisions 3–4 Dec; Day 4 reported evidence. See [Technical Specification](05_Technical_Specification_v1.md).

## ADR 007 amendment — Application and infrastructure gates, December 15, 2026

Task #660735 retains one root Jenkinsfile on native DEV Jenkins. JCasC and Job DSL poll protected main. The application path selects six independent contexts, validates affected Helm configuration, checks tracked source for secrets and scans selected dependencies and every candidate image. Publishing requires passing tests, current scanner data, zero secrets and zero unapproved HIGH or CRITICAL vulnerabilities. Immutable Git tags and registry manifest digests identify each candidate. Deployment requires a later approval.

Terraform changes, the publisher policy and the infrastructure checker select a separate validation stage. It runs formatting, backend-free validation and Trivy configuration checks. Mixed revisions run both paths and require both to pass for publication. A reviewed infrastructure failure stays visible and cannot advance infrastructure approval. Later application-only changes can proceed independently. An infrastructure release requires a successful check of its exact inputs and operator authorization. The job has no apply step.

Retain SSE-S3, AWS-managed SecureString encryption and required outbound HTTPS. Track AWS-0132 and AWS-0104 in the infrastructure review. Scope any future image exception to a named approver, CVE, package version, candidate identity, demonstrated lack of a fix and expiry. See the [validation record](../evidence/660735/application-gates.md).
