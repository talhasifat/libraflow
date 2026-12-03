# Work Breakdown Structure (WBS)

**Project:** LibraFlow · **Date:** 03 December 2026 · **Status:** Proposed planning estimates

This WBS revises the Day 2 companion to Project Plan #659110. It uses one Epic per week, Stories as demonstrable outcomes, and Tasks with a maximum of eight hours each. Known Redmine IDs are listed below. Confirm which revised tasks already exist in Redmine before adding issues. The estimates are for planning.

## W1 · Plan the engagement and run the application locally (#658901)

| Story | Task | Estimate | Status / evidence |
|---|---|---:|---|
| Project initialized #658904 | Select and register the application #658905 | Prior allocation not verified | Resolved |
| Same | Initialize private repository #658911 | Prior allocation not verified | Submitted |
| Requirements and plan #659105 | Analyze guidelines #659106 | Prior allocation not verified | Submitted |
| Same | Prepare BRD #659108 | Prior allocation not verified | Submitted |
| Same | Prepare Project Plan #659110 | Prior allocation not verified | Submitted |
| Technical planning and application readiness (proposed Day 3 story) | Prepare or verify WBS | 1 h | WBS reconciled with Redmine |
| Same | Prepare Technical Specification v1 | 2 h | v1.6 diagram, spec and ADRs reviewed |
| Same | Complete Redmine project planning | 1 h | Four weekly Epics with dated Stories/Tasks |
| Same | Run and verify app locally | 1 h | Functional evidence and inventory; initial profile if feasible |
| Same | Set up Databricks and test data path | 2.5 h | Export → S3 → Files API volume → job proof |
| Same | Consolidate checkpoint evidence | 0.5 h | Links on Redmine |
| Checkpoint 1 readiness | Review and demonstrate Week 1 deliverables | 4 h | Lead feedback and approval result |
| Same | Address checkpoint findings / capture local profile | 4 h | Updated evidence or documented blocker |

Day 1–2 aggregate estimate 16 h and actual 16.5 h from the supplied screenshot. Day 3 proposed estimate 8 h; Day 4 proposed 8 h. The 32 h Week 1 plan includes the previous aggregate, not individually invented allocations. Day 3 task order should prioritize the data path and local run if access/time is tight.

## W2 · Build and deploy DEV and PROD (Dec 7–11)

| Day | Story | Task / expected evidence | Est. |
|---|---|---|---:|
| Dec 7 | Containerized application | Inspect service dependencies and create Dockerfiles; build/test each image | 4 h |
| Dec 7 | Reproducible DEV | Define Vagrant VM and pinned K3s bootstrap; demonstrate rebuild | 4 h |
| Dec 8 | Reproducible cloud | Implement Terraform backend bootstrap, VPC, subnet, IGW, route, SG, naming/tags | 4 h |
| Dec 8 | Same | Implement scoped IAM, per-service ECR, EC2/EBS and Cloud-init; plan/apply evidence | 4 h |
| Dec 9 | Kubernetes workloads | Write base manifests, data PVCs, ClusterIP, probes and DEV overlay; deploy DEV | 4 h |
| Dec 9 | Same | Configure secrets, ingress, ECR auth and PROD overlay; deploy PROD via SSM | 4 h |
| Dec 10 | Production capacity | Profile workloads with two stateless replicas, surge and jobs; tune requests/limits | 4 h |
| Dec 10 | Same | Verify restart and startup, restricted ingress and functionality; capture evidence | 4 h |
| Dec 11 | Checkpoint 2 | Rebuild/verify both environments and AWS compliance | 4 h |
| Dec 11 | Same | Demonstrate platform and resolve findings | 4 h |

## W3 · Automate safe releases and make health visible (Dec 14–18)

| Day | Story | Task / expected evidence | Est. |
|---|---|---|---:|
| Dec 14 | Automated release | Configure Jenkins Docker/JCasC, credentials and SCM polling; detect affected services | 4 h |
| Dec 14 | Same | Implement unit/integration, build, Trivy gate and immutable digest record | 4 h |
| Dec 15 | Safe promotion | Deploy/test DEV and store evidence; enforce approval and exact digest | 4 h |
| Dec 15 | Same | Automate SSM PROD rollout and rollback; verify failed release handling | 4 h |
| Dec 17 | Operational health | Implement metrics/logs, seven-day retention, dashboard and SNS alarms | 4 h |
| Dec 17 | Same | Configure external/internal probes, agreed SLO; demonstrate alert and startup checks | 4 h |
| Dec 18 | Checkpoint 3 | Run continuous traffic during independent release and rollback; archive results | 4 h |
| Dec 18 | Same | Demonstrate safe release, service health and alert; address findings | 4 h |

Dec 16: holiday, no work; stop resources before holiday.

## W4 · Prove recovery, security, data flow and handover readiness (Dec 21–24)

| Day | Story | Task / expected evidence | Est. |
|---|---|---|---:|
| Dec 21 | Data protection | Implement database backup jobs and S3 policies, verify backup integrity | 4 h |
| Dec 21 | Same | Rehearse restore and node/pod failure, measure RTO/RPO | 4 h |
| Dec 22 | Secure platform | Test SG, NetworkPolicies, RBAC, IAM/job identity, secrets and TLS | 4 h |
| Dec 22 | Automated data flow | Schedule incremental export and Files API upload; verify raw retention | 4 h |
| Dec 23 | Trusted business report | Deploy Databricks code, checks, MERGE, dashboard and failure notification | 4 h |
| Dec 23 | Same | Test same-day rerun, backfill and rebuild; capture dashboard and failure evidence | 4 h |
| Dec 24 | Handover ready | Finalize runbook, recovery test report, cost report, tech spec and ADRs | 4 h |
| Dec 24 | Same | Checkpoint 4 demonstration and findings; confirm cost and stop resources | 4 h |

## Freeze and handover (Dec 28–30)

Track under the lead-approved closure structure; no additional weekly Epic assumed.

| Date | Task / evidence | Est. |
|---|---|---:|
| Dec 28 | Feature freeze: fix approved defects, verify final docs and cleanup plan | 8 h |
| Dec 29 | Final release tag, declaration, <=8 slides and rehearsal | 8 h |
| Dec 30 | Live presentation, destroy, cleanup proof, reflection and final ticket/time reconciliation | 8 h |

**Proposed working-time budget:** 32 + 40 + 32 + 32 + 24 = 160 h over 20 working days. Adjust estimates openly after actual profiling and checkpoint feedback. Each Task needs Goal / Approach / Done when, self-assignee, dates, priority, estimate, actual time and evidence in Redmine.

**References:** R §§2–7; T §§1–6; M; V.
