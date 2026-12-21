# Redmine — Full Month Plan

**Project:** LibraFlow | **Engineer:** Talha Hossain SIfat | **Trainee ID:** 30260  
**Revision:** 04 December 2026 | **Timezone:** Asia/Dhaka | **Status:** Revised for review; lead approval pending.

## 1. Use this plan in Redmine

Create or update issues only inside your own trainee project, not the parent project or mini-projects. This is a proposed issue plan, not a Redmine export or a claim that tickets were created. Match existing issues before creating any new one. Internal keys below are planning references, not Redmine IDs.

- Assignee for every issue: Talha Hossain SIfat (30260). Tracker: Epic → Story → Task. Each Task has Goal, Approach, Done when, start/due date, estimate and priority; actual hours and AI Contributed Hour must be entered only from real records. Story/Epic estimates are rollups, not additional work or time entries.
- The dated plan for Dec 1–3 is a proposed reconciliation of existing kickoff/planning work. Original Day 1–2 totals were 16 h estimated and 16 h 30 min spent; individual dates, allocations and later actuals were not supplied. Do not backdate or change historical estimates merely to match this plan. Keep existing Submitted/Resolved states until trainer review; for new work use New → In Progress → Closed with evidence. Reconcile displayed 100% and Dec 2 due date on Epic #658901 against actual checkpoint scope.
- Use exactly four Epics (W1–W4). Finalization and handover on Dec 28–30 are two Stories under W4, not a fifth Epic. W4 is due Dec 30; its Checkpoint 4 Story and must-haves 6–10 remain due Dec 24. Preserve existing issue IDs and reparent any existing closure issues rather than creating duplicates, subject to the lead’s review. All unassigned IDs are to be filled in Redmine.
- Day 4 retains the proposed five hours for data work and three hours for documents/evidence/checkpoint. If the deferred S3 step cannot be completed on Dec 4, report the blocker or decision today, obtain lead feedback and finish before CP2. The Dec 7 contingency is a recovery allowance, not permission to miss the checkpoint; re-estimate/escalate if insufficient.

## 2. Working calendar and Epics

| Epic | Subject | Start | Due | Task hours | Existing ID |
|---|---|---|---|---:|---|
| W1 | W1 · Plan the engagement and run the application locally | 2026-12-01 | 2026-12-04 | 32 | #658901 |
| W2 | W2 · Build and deploy DEV and PROD | 2026-12-07 | 2026-12-11 | 40 | Pending |
| W3 | W3 · Automate safe releases and make health visible | 2026-12-14 | 2026-12-18 | 32 | Pending |
| W4 | W4 · Prove recovery, security, data flow and complete handover | 2026-12-21 | 2026-12-30 | 56 | Pending |

**Non-working days:** Dec 5–6, 12–13, 19–20, 26–27 (Saturday/Sunday); Dec 16 and 25 (holidays). No planned work or EC2 startup on those days. Stop servers before each holiday/weekend; automate daily stop/start on workdays. Dec 31 is outside the engagement. Planned effort: 160 h, 20 working days; 8 h per day is a planning assumption, not actual attendance or a mandatory time claim.

## 3. Story hierarchy

All Stories use their Epic as parent, with dates spanning their planned Tasks. Priority Normal unless blocking; use the actual Redmine status if already created. The outcome is achieved when all child Tasks have their required evidence and any lead approval is recorded.

| Key | Parent Epic | Story subject / outcome | Start | Due | Task hours | Existing ID |
|---|---|---|---|---|---:|---|
| W1-S1 | W1 | LibraFlow project initialized | 2026-12-01 | 2026-12-01 | 8 | #658904 |
| W1-S2 | W1 | Project requirements and plan documented | 2026-12-02 | 2026-12-02 | 8 | #659105 |
| W1-S3 | W1 | Verify local execution and complete technical planning | 2026-12-03 | 2026-12-03 | 8 | Pending |
| W1-S4 | W1 | Finalize project planning and validate data engineering readiness for Checkpoint 1 | 2026-12-04 | 2026-12-04 | 8 | Pending |
| W2-S1 | W2 | Build reproducible DEV and resolve outstanding feasibility findings | 2026-12-07 | 2026-12-07 | 8 | Pending |
| W2-S2 | W2 | Prepare AWS infrastructure and private image repositories | 2026-12-08 | 2026-12-08 | 8 | Pending |
| W2-S3 | W2 | Deploy the application in both Kubernetes environments | 2026-12-09 | 2026-12-09 | 8 | Pending |
| W2-S4 | W2 | Prove production capacity, lifecycle and Checkpoint 2 | 2026-12-10 | 2026-12-11 | 16 | Pending |
| W3-S1 | W3 | Automate affected-service builds and security checks | 2026-12-14 | 2026-12-14 | 8 | Pending |
| W3-S2 | W3 | Automate same-image promotion and rollback | 2026-12-15 | 2026-12-15 | 8 | Pending |
| W3-S3 | W3 | Make service health and alerts visible | 2026-12-17 | 2026-12-17 | 8 | Pending |
| W3-S4 | W3 | Prove safe release and health at Checkpoint 3 | 2026-12-18 | 2026-12-18 | 8 | Pending |
| W4-S1 | W4 | Prove data recovery and rehearse a server failure | 2026-12-21 | 2026-12-23 | 8 | #660751 |
| W4-S2 | W4 | Automate and validate daily business reporting | 2026-12-21 | 2026-12-23 | 12 | Pending |
| W4-S4 | W4 | Prepare handover evidence and prove Checkpoint 4 | 2026-12-24 | 2026-12-24 | 8 | Pending |
| W4-S5 | W4 | Freeze the final release and handover package | 2026-12-28 | 2026-12-29 | 16 | Pending |
| W4-S6 | W4 | Hand over the platform and remove AWS resources | 2026-12-30 | 2026-12-30 | 8 | Pending |

## 4. Epic and Story descriptions

Use the dates and estimates from sections 2–3, with yourself as assignee. For new issues, set priority Normal unless the issue blocks work; set status New until started. Existing Redmine values take precedence until reconciled. Each row below is a ready-to-copy Goal / Approach / Done when description. Lead approval is required where the checkpoint calls for it.

| Issue key | Goal | Approach | Done when |
|---|---|---|---|
| W1 | Agree the plan and run the app locally. | Complete kickoff, documents, local tests and full data-path feasibility. | CP1 evidence complete and lead outcome recorded. |
| W2 | Run DEV and PROD from code. | Provision VM/AWS and deploy Kubernetes with measured resource settings. | Both environments reproducible, functional and compliant; CP2 outcome recorded. |
| W3 | Release safely and see failures. | Automate checked images, approval, rollback and monitoring. | Same-image release, no-interruption rollback and health/alert/SLO proof; CP3 outcome recorded. |
| W4 | Prove readiness and complete the handover. | Test backup/restore, security, daily reporting and operating documents by Dec 24; then fix only permitted issues, submit the final release, present and destroy. | Must-haves 6–10 demonstrated and CP4 outcome recorded by Dec 24; final submission, handover, cleanup proof and reflection complete by Dec 30. |
| W1-S1 | Initialize the project. | Verify application selection, GitHub and Redmine setup. | Selection and repository/setup evidence linked. |
| W1-S2 | Describe the requirements and plan. | Analyze guidelines and prepare BRD and plan. | Prior submissions reconciled and review status recorded. |
| W1-S3 | Prove local application readiness. | Build and test Compose; record resource and design evidence. | Healthy stack, passing workflows, benchmark and technical planning drafts. |
| W1-S4 | Complete Checkpoint 1 readiness. | Validate full data path, finalize documents and present evidence. | Raw S3, Databricks job and source reconciliation plus planning/lead evidence; blockers disclosed. |
| W2-S1 | Create a reproducible DEV base and resolve earlier findings. | Complete any CP1 recovery; provision VM and Kubernetes base manifests. | Previous checkpoint resolved and local Kubernetes base ready. |
| W2-S2 | Establish permitted AWS resources. | Provision network, state, IAM, ECR and node from reviewed code. | Tagged resources and ready node with working authorized access. |
| W2-S3 | Run both Kubernetes environments. | Deploy tested images, configuration, migrations, storage and ingress. | Ready workloads and successful application workflows in DEV and PROD. |
| W2-S4 | Prove capacity and repeatable operations. | Profile replicas, test scheduled lifecycle, rebuild and present CP2. | Measured capacity, restart/rebuild evidence and checkpoint result. |
| W3-S1 | Automate independent builds. | Detect affected services, test, build, scan and publish immutable images. | Correct build triggered and failing candidate blocked. |
| W3-S2 | Promote the exact DEV-tested image. | Verify DEV, require approval, deploy PROD and roll back failures. | Same digest and automatic rollback proof. |
| W3-S3 | Make platform health visible. | Collect logs/metrics, agree service indicators and configure alerts. | All services visible and test alert delivered. |
| W3-S4 | Demonstrate safe change and visible health. | Test under continuous traffic and show checkpoint evidence. | Release/rollback and CP3 proof with lead result. |
| W4-S1 | Prove data recovery and review handover safeguards. | Verify isolated restore, a controlled workload failure, access restrictions and rebuild procedures. | Restore integrity, measured workload recovery, security findings and reproducibility evidence with limitations. |
| W4-S2 | Produce trusted daily business reporting. | Schedule export and job, validate data, publish and test replay. | Multiple automatic runs, report, alert, rerun/backfill/rebuild proof. |
| W4-S4 | Prepare a usable handover. | Complete documents, cost evidence and CP4 demo. | Lead outcome and operational/recovery/cost/final-spec evidence. |
| W4-S5 | Freeze the reviewed release. | Finish approved fixes, review docs, tag and submit declaration/slides. | Final release and submission recorded before freeze. |
| W4-S6 | Finish the engagement. | Present, initiate destroy, verify cleanup and reflect. | Handover result, no remaining trainee-owned billable resources and actual time records. |

## 5. Tasks — ready to copy into Redmine

For each Task, set start and due date to the day heading, parent to the listed Story, assignee to yourself, estimate and priority as stated. Record actual hours, AI contribution and evidence after work. Existing ticket IDs override planning keys.

### Day 01 — Tuesday, 01 December 2026 (8 h)

**W1-S1-T01 — Select and register LibraFlow** (#658905)

Parent: W1-S1 | Estimate: 2 h | Priority: Normal | Status: Resolved (prior record).

- **Goal:** Register the approved application.
- **Approach:** Check the selection sheet and record the application/category.
- **Done when:** Approved selection row and ticket evidence.

**W1-S1-T02 — Initialize the private GitHub repository** (#658911)

Parent: W1-S1 | Estimate: 4 h | Priority: Normal | Status: Submitted (prior record).

- **Goal:** Prepare the project source repository.
- **Approach:** Verify private access, lead collaborator and application-only first commit.
- **Done when:** Repository link and first-commit/collaborator evidence.

**W1-S1-T03 — Verify Redmine project setup**

Parent: W1-S1 | Estimate: 2 h | Priority: Normal | Status: Setup reported; ticket/actual allocation unverified.

- **Goal:** Prepare the private project for work tracking.
- **Approach:** Check project, assignee and existing tickets; link to existing setup evidence.
- **Done when:** Correct project and kickoff evidence recorded.

### Day 02 — Wednesday, 02 December 2026 (8 h)

**W1-S2-T01 — Analyze project guidelines and documentation standards** (#659106)

Parent: W1-S2 | Estimate: 2 h | Priority: Normal | Status: Submitted (prior record).

- **Goal:** Identify binding requirements.
- **Approach:** Map handbook, AWS, Redmine, data and timeline rules; compare mini-project standards if available.
- **Done when:** Guideline analysis linked to the existing task.

**W1-S2-T02 — Prepare the Business Requirements Document** (#659108)

Parent: W1-S2 | Estimate: 3 h | Priority: Normal | Status: Submitted (prior record).

- **Goal:** Describe client outcomes and acceptance evidence.
- **Approach:** Map the ten must-haves to checkpoints; review scope and stakeholders.
- **Done when:** BRD submitted and review status recorded.

**W1-S2-T03 — Prepare the Project Plan** (#659110)

Parent: W1-S2 | Estimate: 3 h | Priority: Normal | Status: Submitted (prior record).

- **Goal:** Set delivery dates, risks and dependencies.
- **Approach:** Map the 20 working days and checkpoints to the WBS.
- **Done when:** Plan submitted with dates and dependencies.

### Day 03 — Thursday, 03 December 2026 (8 h)

**W1-S3-T01 — Build and configure the local Compose stack**

Parent: W1-S3 | Estimate: 4 h | Priority: Normal | Status: Reported complete by Day 4; exact date/issue/closure unverified.

- **Goal:** Run all application components consistently.
- **Approach:** Use five multi-stage non-root Dockerfiles and the eight-container Compose stack; check migrations and health.
- **Done when:** Dockerfiles, Compose configuration and eight healthy containers evidenced.

**W1-S3-T02 — Test local workflows and capture the resource baseline**

Parent: W1-S3 | Estimate: 2 h | Priority: Normal | Status: Reported complete by Day 4; exact date/issue/closure unverified.

- **Goal:** Prove the application runs before Kubernetes.
- **Approach:** Run concurrent borrow/return workflows, check notifications and replay; record memory and image sizes.
- **Done when:** Two passing workflows, eight-container benchmark and logs.

**W1-S3-T03 — Prepare technical design and work breakdown**

Parent: W1-S3 | Estimate: 2 h | Priority: Normal | Status: Drafts available; actual time/submission unverified.

- **Goal:** Document platform choices.
- **Approach:** Review architecture, WBS, technical specification and decision records.
- **Done when:** Reviewable drafts and known Redmine hierarchy.

### Day 04 — Friday, 04 December 2026 — Checkpoint 1 (8 h)

**W1-S4-T01 — Validate direct Databricks upload from loan data**

Parent: W1-S4 | Estimate: 2 h | Priority: High | Status: Passed (user report); Redmine closure unverified.

- **Goal:** Prove data can reach Databricks.
- **Approach:** Read loans_db.public.loans, export JSONL, push to managed volume and compare SHA-256 and SQL counts.
- **Done when:** One loan, one borrow, one return, RETURNED status and matching checksum.

**W1-S4-T02 — Complete the S3 and Databricks job feasibility test**

Parent: W1-S4 | Estimate: 3 h | Priority: High | Status: Pending; AWS provisioning deferred by user.

- **Goal:** Meet the full Week 1 data path requirement.
- **Approach:** After AWS approval, provision private raw S3 from code, retain the same JSONL, push to volume, execute a small defined Databricks job; make export repeatable by date.
- **Done when:** S3 key, matching file, job run ID and source/result reconciliation; otherwise report blocker and replan.

**W1-S4-T03 — Finalize planning documents and monthly Redmine plan**

Parent: W1-S4 | Estimate: 2 h | Priority: High | Status: Revised drafts prepared; submission unverified.

- **Goal:** Provide a consistent planning package.
- **Approach:** Review BRD, plan, WBS, specification, diagram and ADRs; reconcile existing issues and missing IDs.
- **Done when:** Four required documents and dated Epics/Stories/Tasks ready for lead review.

**W1-S4-T04 — Present Checkpoint 1 evidence and record feedback**

Parent: W1-S4 | Estimate: 1 h | Priority: High | Status: Checkpoint result unconfirmed.

- **Goal:** Show local execution and actual planning/data readiness.
- **Approach:** Link documents, test evidence and limitations in Redmine; show live proof and record lead decision.
- **Done when:** Evidence page, decision or missed-checkpoint recovery plan; actual time logged.

### Day 05 — Monday, 07 December 2026 (8 h)

**W2-S1-T01 — Resolve outstanding Checkpoint 1 findings**

Parent: W2-S1 | Estimate: 2 h | Priority: High | Status: New (planned).

- **Goal:** Clear the earlier checkpoint before Checkpoint 2.
- **Approach:** If S3/job remains open, obtain approval, complete the test and record lead re-review; otherwise use time for DEV readiness.
- **Done when:** Prior checkpoint passed or explicit escalation/replan; no false closure.

**W2-S1-T02 — Create the reproducible DEV virtual machine**

Parent: W2-S1 | Estimate: 3 h | Priority: Normal | Status: New (planned).

- **Goal:** Build the local Kubernetes host from code.
- **Approach:** Pin VM/K3s versions, provision Vagrant/VirtualBox Ubuntu, install K3s and verify access.
- **Done when:** Clean VM build and Ready node; setup commands recorded.

**W2-S1-T03 — Create base Kubernetes workloads and DEV settings**

Parent: W2-S1 | Estimate: 3 h | Priority: Normal | Status: New (planned).

- **Goal:** Translate the verified Compose inventory to Kubernetes.
- **Approach:** Define Deployments/StatefulSets, PVCs, services, probes, secrets and migration jobs; begin DEV test.
- **Done when:** Base/DEV manifests validate and workloads start; no duplicate migration race.

### Day 06 — Tuesday, 08 December 2026 (8 h)

**W2-S2-T01 — Provision network and infrastructure state from code**

Parent: W2-S2 | Estimate: 4 h | Priority: High | Status: New (planned).

- **Goal:** Create the approved AWS foundation.
- **Approach:** Confirm region/CIDR/budget/approval; create private state backend, VPC, subnet, IGW, routes, security group and tags.
- **Done when:** Reviewed plan/apply, correct scope and private state; cost check recorded if AWS available.

**W2-S2-T02 — Provision IAM, ECR and the production node**

Parent: W2-S2 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Create the permitted production infrastructure.
- **Approach:** Create scoped roles with required boundary, five app image repos, t3a.medium with encrypted gp3, SSM and pinned cloud-init.
- **Done when:** Tagged resources, SSM registration and K3s Ready; no prohibited resources. Configure initial approved shutdown/startup automation before end of first EC2 workday or stop via authorized scripted command and report the automation gap.

### Day 07 — Wednesday, 09 December 2026 (8 h)

**W2-S3-T01 — Publish images and deploy DEV from code**

Parent: W2-S3 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Run the verified images on DEV Kubernetes.
- **Approach:** Build/scan/tag images, push to per-service ECR, implement pull auth; apply DEV overlay and execute migrations and workflow tests.
- **Done when:** Image digests, DEV Ready workloads and functional evidence.

**W2-S3-T02 — Deploy PROD with restricted ingress and secrets**

Parent: W2-S3 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Run LibraFlow on the assigned EC2.
- **Approach:** Use SSM, PROD overlay, PVCs, scoped configuration and trusted ingress plan; apply network restrictions and two stateless replicas subject to fit.
- **Done when:** PROD workloads Ready, authorized app access and functional proof; DB/broker/admin ports not public.

### Day 08 — Thursday, 10 December 2026 (8 h)

**W2-S4-T01 — Measure production resource use and tune replicas**

Parent: W2-S4 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Prove capacity on the single node.
- **Approach:** Measure CPU/RAM/disk at startup, load, jobs and rollout surge; set requests/limits, check worker concurrency and CPU credits.
- **Done when:** Document measured allocatable capacity, requests, observed use and rollout headroom; escalate any failed fit.

**W2-S4-T02 — Automate working-day startup and shutdown**

Parent: W2-S4 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Control cost without manual daily setup.
- **Approach:** Complete and test approved scheduled stop/start, skip holidays/weekends, refresh ECR auth, discover IP and verify health after restart.
- **Done when:** Start/stop and restart evidence, protected data and no unexpected holiday start; record cost.

### Day 09 — Friday, 11 December 2026 — Checkpoint 2 (8 h)

**W2-S4-T03 — Verify both environments can be rebuilt**

Parent: W2-S4 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Prove code-only provisioning and application readiness.
- **Approach:** Run clean DEV rebuild and safe PROD recreation procedure with protected data; verify tags, versions, secrets and workflows.
- **Done when:** Rebuild logs, Kubernetes inventory and resource/cost evidence.

**W2-S4-T04 — Demonstrate Checkpoint 2 and resolve findings**

Parent: W2-S4 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Show all must-haves 1–3 working.
- **Approach:** Prepare evidence page, demonstrate both environments, capture approval/findings and stop before weekend.
- **Done when:** Lead outcome recorded, evidence linked, unresolved findings replanned.

### Day 10 — Monday, 14 December 2026 (8 h)

**W3-S1-T01 — Configure Jenkins and detect affected services**

Parent: W3-S1 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Automate pipeline startup without public webhook.
- **Approach:** Set up Docker/JCasC, protected credentials, SCM polling and dependency-aware change detection.
- **Done when:** Commit triggers the correct build; unrelated services excluded.

**W3-S1-T02 — Automate tests, image build and security gate**

Parent: W3-S1 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Produce one checked release candidate.
- **Approach:** Run service tests, build once, run Trivy, fail on unapproved HIGH/CRITICAL findings; push immutable image.
- **Done when:** Pipeline logs, scan result, commit and digest; blocked candidate does not deploy.

### Day 11 — Tuesday, 15 December 2026 (8 h)

**W3-S2-T01 — Deploy and validate the exact image in DEV**

Parent: W3-S2 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Require DEV success before release approval.
- **Approach:** Apply Kustomize, wait for rollout, run automated smoke/integration tests and record digest; configure authorized approval.
- **Done when:** DEV evidence tied to digest; failed tests cannot reach PROD.

**W3-S2-T02 — Automate PROD promotion and rollback**

Parent: W3-S2 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Release only the DEV-tested image after approval.
- **Approach:** Use scoped SSM command; deploy digest, check rollout/traffic and restore previous digest on failure; retain rollback artifact.
- **Done when:** Promotion and failed-release test logs; stop before Dec 16 holiday.

### Day 12 — Thursday, 17 December 2026 (8 h)

**W3-S3-T01 — Collect service logs and health metrics**

Parent: W3-S3 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Make every workload visible.
- **Approach:** Configure lightweight collection, CloudWatch dashboards, seven-day retention and resource limits.
- **Done when:** Per-service and dependency health/logs visible, retention confirmed.

**W3-S3-T02 — Configure service-level measures and alerts**

Parent: W3-S3 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Detect failures and deliver alerts.
- **Approach:** Agree service hours and target, measure success/latency; configure SNS, missing-data rules and failure probes.
- **Done when:** Measured service indicators and delivered alert; cost reviewed.

### Day 13 — Friday, 18 December 2026 — Checkpoint 3 (8 h)

**W3-S4-T01 — Test independent release and zero-interruption rollback**

Parent: W3-S4 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Prove a safe change under live traffic.
- **Approach:** Use continuous requests before/during/after good and bad releases, verify unchanged services and exact digests.
- **Done when:** Request counts/errors, latency and rollback results; no downtime claim without measured proof.

**W3-S4-T02 — Demonstrate Checkpoint 3 and resolve findings**

Parent: W3-S4 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Show must-haves 4–5.
- **Approach:** Present release, rollback, health, alert and agreed SLO; record feedback, cost and stop before weekend.
- **Done when:** Checkpoint evidence and lead decision; issues recorded.

### Day 14 — Monday, 21 December 2026

Daily task estimates can differ from the eight-hour office-day baseline.

**[#660752](https://redmine.bjitgroup.com/issues/660752) — Restore database backups and verify library consistency**

Parent #660751 · Dec 21 · Estimate 3 h · MH06.

Verify the latest sealed backup in isolated stores. Compare library records and relationships, measure restore time and assess the recovery point. Existing backup automation is tracked separately in [#660748](https://redmine.bjitgroup.com/issues/660748).

**[#660753](https://redmine.bjitgroup.com/issues/660753) — Rehearse a controlled production failure and measure recovery**

Parent #660751 · Dec 21 · Estimate 1 h · MH06.

Observe automatic recovery after deleting one stateless application pod. Record timing, endpoint samples, persistent data consistency and the workload-only scope.

**[#660754](https://redmine.bjitgroup.com/issues/660754) — Review least access, secrets and network restrictions**

Parent #660751 · Dec 21 · Estimate 2 h · MH07.

Review published image scans, IAM and workload identity, IMDS, RBAC, NetworkPolicies and reachable routes. Verify private API TLS and record the separate office application HTTP constraint. [Security review](security-verification.md)

**[#663647](https://redmine.bjitgroup.com/issues/663647) — Verify infrastructure reproducibility and finalize rebuild runbook**

Parent #660751 · Dec 21–23 · Estimate 2 h · MH02 and MH10.

Validate version-controlled infrastructure and deployed image provenance, reuse Week 2 evidence and finalize rebuild instructions. The instructor-requested timed rebuild remains outstanding. Lead approval of the alternative is pending. [Runbook](06-runbook.md#rebuild-from-code)

**W4-S2-T01 — Automate the daily loan export and Databricks processing**

Parent: W4-S2 | Estimate: 4 h | Priority: High | Status: New (planned).

- **Goal:** Start daily run history early in Week 4.
- **Approach:** Reuse CP1 exporter/job, implement incremental watermark, scoped identity, scheduled upload then job, and raw-file checks.
- **Done when:** First automatic run, raw/volume keys and source reconciliation; schedule subsequent workdays.

### Day 15 — Tuesday, 22 December 2026 (8 h)

**W4-S2-T02 — Validate and publish daily loan metrics**

Parent: W4-S2 | Estimate: 4 h | Priority: High | Status: New (planned).

- **Goal:** Produce a trusted daily report.
- **Approach:** Define bronze/silver/gold in code, MERGE by loan key, handle dates and late changes, add quality checks and failure email; deploy dashboard.
- **Done when:** Daily job history, correct borrow/return counts, dashboard and failed-check notification.

### Day 16 — Wednesday, 23 December 2026 (8 h)

**W4-S2-T03 — Prove reruns, backfills and rebuilds**

Parent: W4-S2 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Make historical reporting reproducible.
- **Approach:** Run same date twice, backfill from retained raw, rebuild silver/gold safely in test scope and compare; verify failure keeps last valid report.
- **Done when:** No duplicates, matching totals, failure/email evidence and multiple daily runs.

### Day 17 — Thursday, 24 December 2026 — Checkpoint 4 (8 h)

**W4-S4-T01 — Finalize operating, recovery and cost documents**

Parent: W4-S4 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Prepare the handover package.
- **Approach:** Complete runbook, recovery plan/test report, cost report, final specification and ADRs; capture actual versus monthly estimate.
- **Done when:** Reviewed documents with links, current cost evidence and known issues.

**W4-S4-T02 — Demonstrate Checkpoint 4 and resolve findings**

Parent: W4-S4 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Prove must-haves 6–10.
- **Approach:** Show recovery, security, multi-day reports, rerun/rebuild, alerts, costs and documentation; stop before holiday/weekend.
- **Done when:** Lead decision, evidence links and only approved follow-up defects.

### Day 18 — Monday, 28 December 2026 — Feature freeze (8 h)

**W4-S5-T01 — Resolve approved defects after feature freeze**

Parent: W4-S5 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Stabilize the existing platform without new features.
- **Approach:** Fix only approved issues, rerun acceptance tests and update known limitations.
- **Done when:** Regression proof and freeze compliance; no new features.

**W4-S5-T02 — Review handover documents and cleanup sequence**

Parent: W4-S5 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Prepare final operational handover.
- **Approach:** Verify final spec, runbooks, cost evidence and safe destroy order; draft release declaration and slides.
- **Done when:** Reviewed evidence and destruction inventory; cost check recorded.

### Day 19 — Tuesday, 29 December 2026 — Final freeze (8 h)

**W4-S5-T03 — Finalize the release declaration and presentation**

Parent: W4-S5 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Submit the frozen release and results.
- **Approach:** Confirm PROD digests, measured SLO/recovery/cost, known issues and final release tag; prepare up to eight slides.
- **Done when:** Release tag, declaration and slides on Redmine before final freeze.

**W4-S5-T04 — Rehearse the final handover using the frozen release**

Parent: W4-S5 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Prepare the live demo without modifying frozen code.
- **Approach:** Rehearse application, release proof, health/alert and recovery using the approved frozen setup; confirm demo and cleanup steps.
- **Done when:** Rehearsal notes, submitted slide/declaration links and frozen release confirmed.

### Day 20 — Wednesday, 30 December 2026 — Final handover (8 h)

**W4-S6-T01 — Present and defend the finished platform**

Parent: W4-S6 | Estimate: 4 h | Priority: Normal | Status: New (planned).

- **Goal:** Show the client the required live evidence.
- **Approach:** Start platform before slot, present results and demonstrate app, safe release, alert and recovery; begin destroy live.
- **Done when:** Handover outcome recorded and destroy initiated.

**W4-S6-T02 — Destroy resources and complete project closure**

Parent: W4-S6 | Estimate: 4 h | Priority: High | Status: New (planned).

- **Goal:** Leave no trainee-owned billable resources.
- **Approach:** Finish destroy including retained objects/versions, ECR, roles/logs/schedules and backend last; verify inventory/cost, write reflection and close evidence-backed tickets.
- **Done when:** Cleanup proof, reflection, final actual/AI logs and unresolved findings documented.

## 6. Daily and weekly controls

Start of day: choose one or two Tasks, update the plan and blockers. During: note decisions and results. End: push changes with `refs #<actual-ticket-id>`, attach proof, log actual Task time and AI Contributed Hour, update progress and close only evidenced work; stop any running AWS node. Log time on Tasks only, not Stories/Epics. Use approved Redmine activities: Task Analysis, Task Execution, Task Testing, Task Reporting, Task Rework or Study. If blocked, add `BLOCKED:` with the issue and what was tried; notify lead the same day. Bugs link to affected Stories; Incidents record PROD impact, cause and fix. Do not delete tickets or rewrite pushed history.

Cost checks: target Dec 1/4, 7/11, 14/18, 21/24, 28/30 (or two suitable working days per week once resources/access permit). Week 1 historical cost checks are not verified. Record actual spending or no-resource status; no fabricated figures. Include these controls in planned work, not additional invented hours. Keep a short weekly Done/Next/Blockers Wiki and separate linked evidence page before each checkpoint. Missed checkpoints must be passed before the next one.

Sources: official Redmine Guideline §§2–8; Deliverables and Timeline §§1–6; Handbook §§2,5–8; AWS Guideline §5; Data Engineering Guideline §§1–6; Day 4 user report and prior Redmine evidence.
