# Architecture Decision Records (ADRs)

## CP3 monitoring and rollback decisions

Publish readiness and heartbeat through the existing PROD node collector, evaluate them with AWS-managed EC2 signals in CloudWatch, and reuse the verified SNS destination. Gate paging by the enabled calendar and keep missing in-hours telemetry visible in the service SLI. [Independent PROD monitoring ADR](https://github.com/talhasifat/libraflow/blob/45b6baf866b3f64e05ee107174fb7c546f60b54c/docs/adr/0027-prod-readiness-cloudwatch.md)

Keep the existing signed approval and scoped Helm rollback. Treat the read-only rollout timeout as a confirmed failure after the Helm writer exits. Require terminal revision and protected-state checks before recovery, and use the supported 600-second collector interval. [Readiness watch and timeout](https://github.com/talhasifat/libraflow/pull/47) · [Exporter check correction](https://github.com/talhasifat/libraflow/pull/53) · [Verified recovery](https://redmine.bjitgroup.com/attachments/230751)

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

## ADR 007 amendment — Application-only Jenkins, December 15, 2026

Task #660735 retains one root Jenkinsfile on native DEV Jenkins. JCasC and Job DSL poll protected main. The application path selects six independent contexts, validates affected Helm configuration, checks tracked source for secrets and scans selected dependencies and every candidate image. Publishing requires passing tests, current scanner data, zero secrets and zero unapproved HIGH or CRITICAL vulnerabilities. Immutable Git tags and registry manifest digests identify each candidate. Deployment requires a later approval.

Jenkins handles application delivery only. Terraform contributes no build targets or validation stages. The tracked-source secret check covers the entire repository. For each selected candidate, enforce HIGH and CRITICAL dependency, Dockerfile and final image findings before publishing. Compare incoming SCM changes separately from the verification or publication baseline so an unrelated revision cannot publish pending images or mark them delivered.

Retain SSE-S3, AWS-managed SecureString encryption and required outbound HTTPS. Track AWS-0132 and AWS-0104 in the infrastructure review. Scope any future image exception to a named approver, CVE, package version, candidate identity, demonstrated lack of a fix and expiry. See the [validation record](../evidence/660735/application-gates.md).

## ADR 007 amendment — Runtime security for the six application images, December 15, 2026

Task #660735 approved the Story branch push for the three Wolfi Dockerfiles. Commit `ec4d9f2` follows `3a6381c`, which [PR #18](https://github.com/talhasifat/libraflow/pull/18) merged into main. The Python change merged in [PR #19](https://github.com/talhasifat/libraflow/pull/19). Deployment requires separate approval.

**Decision.** Keep npm in the Node build stages and start Book and User directly with Node. The local Prisma CLI still runs User migrations. Apply the Alpine package fixes and keep NGINX unprivileged. Use the digest-pinned Wolfi runtime with Python 3.14 for Loan, Notification and Loan Export. Retain the pinned Python tools stage first because the existing test helper reads the first FROM instruction. Only the pip wheel is mounted during dependency installation. The final images use binary wheels, preserve SQLite and run as UID and GID 10001.

**Rationale.** The Debian images had 47 HIGH findings each without reported fixes. Alpine lacked a compatible binary wheel for the pinned PyMongo version. Wolfi provided glibc compatibility and passed the local runtime checks. The exact Python package revision must remain available for a new build. Review the digest and package revision together on refresh.

**Enforcement.** Application publication requires zero HIGH or CRITICAL findings in selected dependencies, Dockerfiles and final images. Secret findings, scanner failures and a vulnerability database outside the 48-hour window block both modes. Verification-only runs report vulnerability and configuration findings. No vulnerability exceptions are configured. Jenkins executes no Terraform commands. Its repository secret check still covers tracked infrastructure files.

The remediation evidence (CI worktree `evidence/660735/story-660734-verification.md`) records 42 passing application tests across two local runs, a successful frontend build and zero HIGH or CRITICAL findings for all six final images. Jenkins must validate the merged revision independently.

## ADR 007 amendment — Immutable ECR publication, December 15, 2026

**Decision.** [PR #20](https://github.com/talhasifat/libraflow/pull/20) separates manifest and config verification. Docker reported a manifest ID on the Jenkins builder during Build 11 (CI worktree `evidence/660735/build-11-publishing/README.md`). Comparing it with the embedded config digest rejected a valid Book Service push.

Verify the selected revision, candidate ID, image source and revision labels before publication. Require an immutable repository and the exact account, repository and Git tag. Hash the original manifest bytes and match both ECR and the local manifest descriptor. Check the config digest separately when the local engine supplies it. Preserve both identities in the release record.

**Recovery.** Only an explicit missing-tag response permits a push. Verify and reuse matching tags. Stop on conflicts or incomplete readback and keep existing images intact. Reconstruct the release record from verified results on retry. Use a private temporary Docker configuration with cleanup on exit and handled termination. Keep strict Trivy checks and advance the publishing marker only after the entire non-deferred run succeeds.

**Authorization.** ECR publication is approved after an authorized merge through the existing SCM poll. No manual trigger, infrastructure change or DEV or PROD deployment is included. See the publication record (CI worktree `evidence/660735/publication-pr-20/README.md`).

**Verified outcome.** PR #20 merged at `ed0a18f`. SCM-triggered [Build #12](http://192.168.56.57:8080/job/libraflow-main-ci/12/) passed 25 CI tests, 42 application tests and the strict Trivy gate. ECR readback confirmed six manifest and config digests (CI worktree `evidence/660735/publication-pr-20/verified-ecr.json`) across five immutable repositories. The publishing marker advanced to the merge revision. The temporary Docker authentication directory was removed and the earlier Book tag remained intact. Publication completed without deployment.

## ADR 007 amendment — Complete publication candidates, December 15, 2026

**Decision under Task #660739.** Keep affected-service selection and the existing strict publication gate. Generate one canonical, schema-validated [six-component candidate](release-manifest.md) after successful image publication or an eligible Helm-only revision. Inherit exact unchanged entries, including their original Git revisions and evidence. Five services are eligible for both environments. Loan Export is PROD-only and requires separate approval. Publication, DEV testing and PROD deployment are distinct decisions.

**Why.** A build ledger can describe a single changed image. Deployment needs a complete inventory and exact chart inputs even when Jenkins has removed the workspace and expired old artifacts. The initial Build #12 candidate was derived from the original pinned Jenkins and ECR records and six byte-verified registry manifests at `ed0a18f`. Its SHA-256 is `6ae192e8dc5bf255433af842d6a7c268a79509c19f96fbc8c8e152a9716f21a5`.

**Consequences.** Retain verified rows and registry evidence on the trusted Jenkins filesystem before manifest generation. Content-addressed history and a recoverable transaction coordinate the complete manifest pointer and existing publication cursor. Verification-only or deferred runs cannot introduce a new candidate. A failed generation retains its pending receipt. Unexplained marker conflicts block further publication. The state needs protected backup and assumes a single trusted writer.

**Verification status.** Local offline tests and Build #12 replay passed. Operational bootstrap, live Jenkins stage verification, registry writes and deployment remain outside this approval.

### ADR 007 corrective decision | December 15, 2026

The [reviewed recovery procedure](release-manifest.md#exceptional-generation-failure) separates reconstruction from authority to publish a release record. A matching receipt alone cannot establish why Jenkins failed. Normal successful builds remain automatic. Exceptional acceptance requires the original failed generation archive, gate evidence, a separately protected operator decision bound to the build and hashes, and a durable audit. Read-only inspection never reconciles transactions. Publishing preflight can replay an existing validated success intent.

Use the existing Git ancestry and affected-service rules to justify every gap between the complete candidate and the publication cursor. Reject unaccounted application or Helm changes, missing history and orphaned releases. Lock each state operation, restrict file ownership and modes and verify both workspace artifacts before advancing. Preserve the verification cursor, immutable registry checks, strict Trivy gate and separate PROD-only exporter decision.

Option B keeps separately approved CD phases on the same Story branch for one consolidated review, controlled anchor installation, approved merge and SCM-driven verification. The current changes still select all six targets. All 68 Jenkins unit tests passed locally, the controller accepted the Declarative syntax and an isolated replay reproduced the original anchor. Live stage execution, installation and exceptional recovery remain unverified.

### ADR 007 | DEV ECR access and delivery gate, December 15, 2026

**Decision.** Task #660739 uses the [DEV provider and access preflight](dev-ecr-access.md) on the existing K3s node. The native kubelet runs the same checksum-pinned provider as PROD and renews ECR authentication on demand. An isolated Terraform root manages `trainee-30260-libraflow-dev-ecr-pull` and one read-only policy with the BJIT boundary and required project tags. The node key is enrolled separately from Terraform state. Rotation of the underlying IAM key remains an operator responsibility.

**Scope.** Authentication is regional. The three ECR read operations are limited to the five assigned repositories. Keep the publisher unchanged. The publication inventory retains all six components. The DEV gate checks the five eligible registry manifest digests against the source tags, config digests and authenticated readback. The exporter shares Loan Service storage in ECR and remains excluded from DEV by release validation and Helm configuration.

**Control flow.** Preserve the existing ServiceAccount, short-lived exec helper and Helm Secret driver. A root-owned, restricted helper verifies node health, storage and ECR without granting cluster-scoped RBAC to Jenkins. A named stage after successful manifest finalization gates future delivery. A failed readiness check cannot roll back a verified publication. Existing strict scanning and affected-service selection stay in force. The existing Docker socket and namespace edit permissions remain significant trust assumptions.

**Verification.** The DEV K3s activation completed under a temporary Jenkins hold. All three persistent stores became Ready on their original volumes. The Jenkins OS account passed the access and registry checks with a temporary replay of the original anchor. The 85 local tests, Helm lint, digest rendering and native Jenkinsfile validation passed. Running the integrated stage under SCM polling remains part of consolidated verification. No Helm release was applied.

### ADR 007 | Automated DEV Helm delivery, December 15, 2026

**Decision.** For Task #660739, run [DEV delivery](dev-deployment.md) after successful publication finalization and DEV access preflight. Consume the accepted complete manifest, exact chart and a deterministic five-image override. Serialize the job and lock the private delivery directory. Require a reviewed image-only change set, matching migration histories, verified backups and stable live state before upgrading. Keep Loan Exporter excluded. Verify runtime digests, migration exits, original storage and read-only health before allowing further delivery.

**Failure handling.** Keep publication and delivery outcomes independent. Archive sanitized reports before workspace cleanup. Keep recovery data private on DEV. Block delivery on failure and allow a separately authorized retry of the accepted release without republishing. Revision 1 references missing local images, so automatic rollback is unsafe. The private logical backups share the VM and have no full restore test. Business verification and known-good rollback remain separate decisions.

**Controlled verification.** Revalidated the original Build #12 evidence without installing Jenkins state. One upgrade produced Helm revision 2. All five running image digests matched, both migration init containers exited 0, all five HTTP checks returned 200, and the three stores retained their original pods and Bound volumes. Jenkins scheduling resumed and all CI markers were unchanged. The 101 local tests and native syntax validation passed. The direct run used the existing Jenkins identity. SCM-driven stage execution remains pending under consolidated Option B.

### ADR 007 | CD-05 DEV business verification and known-good release, December 15, 2026

**Decision.** Under Task #660739, run [DEV business smoke](dev-deployment.md#business-smoke-tests) immediately after successful DEV deployment. Reuse the existing workflow and health checks. Run Node in the verified User Service container, use a protected dedicated librarian and create a unique synthetic member and one-copy book each time. Preserve existing records. Keep credentials and response bodies out of Jenkins logs and artifacts.

**Trust and failure.** Under the delivery lock, verify the accepted manifest, deployment receipt, live Helm release, workloads, runtime digests and health around the business calls. Require all 15 checkpoints. Archive sanitized results before cleanup and update the private known-good record only on success. Any failed check blocks further delivery without reverting publication. A previous success cannot approve the current candidate. Synthetic records accumulate and an interruption may require a scoped review.

**Operational result.** The existing Jenkins identity ran the same tool using the pinned initial receipt. Revision 2 passed all 15 checks against Build #12 manifest `6ae192e8dc5bf255433af842d6a7c268a79509c19f96fbc8c8e152a9716f21a5`. The five registry digests matched in both passes. Borrow replay reused the original loan, both notifications arrived and returning the book restored inventory. Revision 2 is the initial known-good DEV release for CD-06. The 48 focused tests and native syntax validation passed. SCM-driven integration, rollback testing and PROD authorization remain separate.

### ADR 007 | CD-06 verified DEV rollback, December 15, 2026

**Decision.** Under Task #660739, [automatically recover DEV](dev-deployment.md#automatic-recovery) when an upgraded candidate fails deployment, rollout, health or mandatory business verification. Keep the job failed and block promotion after recovery. Select the known-good Helm number explicitly from the protected, cross-checked deployment and smoke records. Verify the exact historical release, checksums, five digests and permitted image-only difference. Never select revision 1. No Helm mutation is needed when a failed attempt created no revision.

**Limits.** Require compatible migration histories, a rehashed private backup, stable storage and unchanged application Secrets. Refuse stale, missing, pending or conflicting revisions. Disable hooks, use bounded waits and recheck the restored manifest, application identities, health, business workflow and persistence. Never reverse migrations, restore data or rewrite publication history automatically. Preserve the prior known-good receipt independently of the new live Helm number. An interrupted controller, unavailable target or failed recovery requires investigation.

**Controlled result.** A same-image candidate at revision 3 failed a dedicated negative GET with HTTP 404. The shared handler restored revision 2 as revision 4. The five Build #12 digests and 15 business checks passed. All 430 HTTP checks sampled across 86 rounds returned 200. The original pods were retained, so this does not establish availability during image replacement. The delivery exited 1, promotion stayed blocked and scheduling resumed. The 58 focused and 120 consolidated offline tests and native Jenkinsfile validation passed. Actual SCM integration remains pending.

### ADR 007 | CD-07 manual PROD approval, December 15, 2026

**Decision.** Task #660739 uses the installed Jenkins input step after successful DEV business verification and known-good recording. Only the owner-designated human ID `admin` can approve the five DEV applications. Jenkins administrators can respond despite the submitter filter. Check the authenticated return value independently and exclude `libraflow-ci-admin`. Keep the Loan Exporter subject to a separate approval.

**Approver change, December 17.** Build #15 blocked the response from `libraflow-ci-admin` under the original rule. The owner now designates that account for the manual decision. Jenkins validates the submitter and the protocol-4 PROD guard verifies the same identity in the signed receipt. The account also serves controller administration. Keep each request single-use and bound to its verified release. The Build #15 receipt remains blocked and the Loan Exporter still requires separate approval.

**Binding.** Keep a private, single-use request in the DEV attempt directory. Carry its SHA-256 in the waiting pipeline. Check the accepted publication, workspace manifest bytes and checksum, main revision, deployment, protected smoke proof and five digests. Before accepting a positive answer, verify live Helm, workloads, runtime identities and health again. Archive the UTC decision, Jenkins identity, build, revision, manifest and proof hashes. Never use a historical record alone to promote.

**Failure and timing.** Default to rejection. Bound input to 15 minutes on the single executor, decision checks to five and the overall pipeline to 120. A rejected, cancelled, expired or unverified decision stops promotion outside DEV recovery. Retain the publication baseline and known-good DEV release. A hard interruption can prevent audit completion and cannot authorize a release.

**Status.** The local gate passed 55 focused tests and native Jenkinsfile syntax validation. Build #13 delivered Helm revision 5 before this change. Its archived records supplied an offline preview only. Operational validation awaits the consolidated CD-07 through CD-09 integration. No PROD approval or deployment occurred.

### ADR 007 | CD-08 private PROD delivery, December 15, 2026

**Decision.** The CD-07 human decision and signed manifest bind the five DEV-tested image digests. Use AWS-managed SSM loopback forwards with pinned K3s TLS and a forced SSH command. Keep the publisher separate and leave Loan Exporter under its own approval. The guard checks migrations, live health, storage, capacity and a fresh rehashed backup before image changes, then records serialized rollout and recovery state. Keep the previous release and block retries on ambiguous results.

**Verified December 15.** DEV plugin 1.2.896.0 passed signature, package and idempotence checks. The restricted guard, ServiceAccount, namespace RBAC and admission controls were provisioned. Temporary SSH access was tested and revoked. The corrected policy preserves the existing JWT Secret projections. Five current image dry runs passed and five foreign tags were denied. Helm upgrade and same-revision rollback previews passed. During a 675-second PROD access test Kubernetes rejected the expired first token and accepted the renewed one. Renewal is between steps. No single long-running Helm operation was exercised. All 72 focused offline tests passed. PROD remained at revision 6 with unchanged protected state.

**Authorization.** On December 17, 2026, the project owner confirmed BJIT instructor authorization to use the assigned trainee IAM credential in protected Jenkins Credentials for unattended PROD delivery through AWS-managed SSM port forwarding. The ECR publisher keeps its separate identity.

**Activation verified December 17.** Jenkins enrolled the three encrypted PROD credentials, installed the trust pins, and authenticated through both AWS-managed SSM tunnels. The forced command, release-signing key, renewable scoped tokens, RBAC and cleanup passed a non-deploying probe. Jenkins stayed at Build #13 and PROD at Helm revision 6. CD-09 and the consolidated pipeline run remain pending. [Activation and access rollback](prod-deployment.md).

### ADR 007 | CD-09 PROD verification and recovery, December 17, 2026

**CD-09 implementation prepared December 17.** The signed guard verifies all five PROD runtime digests against the approved DEV release. Automatic recovery uses the pinned previous known-good Helm revision, protects migrations and persistent resources, and verifies three health and digest samples before recording recovery. Short-lived tokens renew during Helm commands. Ambiguous writes and failed rollback retain the pending record. The 83 focused tests, native Jenkinsfile validation and read-only PROD dry runs passed. Live deployment and rollback remain pending. [Recovery runbook](prod-deployment.md#cd-09-recovery-and-integration).

**Milestone 2 review, December 17.** Jenkins quiet-down is active at Build #13. The matching protocol-2 guard was installed after a checksum-verified backup of the CD-08 worker. PROD revision 6, eight ready workloads and four Bound claims passed the protected baseline readback. Token renewal during a read-only watch and a scoped rollback preview passed. Keep Jenkins on hold through PR review. A separate approval is required for deployment.

**Operational checks replace the fixed PROD window.** Before dispatch, Jenkins verifies the assigned EC2 instance is running with healthy status checks and reads the next enabled shutdown from the live Scheduler calendar. The signed guard uses that deadline and checks for active or imminent Loan Exporter work from the live CronJob. It shares the backup collector’s lock during Helm writes and recovery and preserves the fresh backup, manual approval, strict Trivy, runtime digest and rollback requirements. Build #14 was cancelled during tests at the owner’s request. The fresh run requires the updated revision on main and the matching protocol-3 guard and collector.
