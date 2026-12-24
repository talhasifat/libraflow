# LibraFlow v1.0.0 | Official release declaration

**Version 1.0.0 | 24 December 2026 | Asia/Dhaka | Final project submission**

[Release and exact tag target](https://github.com/talhasifat/libraflow/releases/tag/v1.0.0) · [Handover index](README.md) · [Submission evidence](https://redmine.bjitgroup.com/issues/660765)

## What is running

LibraFlow supports member registration, catalog search, borrowing, returns, inventory management and notifications. This release freezes the repository and its operational handover. Publishing it does not redeploy PROD.

| Reference | Verified baseline |
| --- | --- |
| Repository | Annotated tag `v1.0.0` on the reviewed main merge. The release notes and external evidence record its exact commit. |
| Before declaration | `eef2eb6abbb4126e8e475d31973fbff1fb4a69f2` ([PR #68](https://github.com/talhasifat/libraflow/pull/68)). Changes since the deployed build cover recovery tools and documentation. |
| Application | Jenkins `libraflow-main-ci` [build #45](https://redmine.bjitgroup.com/issues/660765), source [`f4fe9fa044d8a766c2fd160e9f3a1092828221d4`](https://github.com/talhasifat/libraflow/commit/f4fe9fa044d8a766c2fd160e9f3a1092828221d4), SUCCESS. |
| PROD | Helm release `libraflow` in `libraflow-prod`, protected revision **42**. Five running image IDs match DEV smoke evidence, the approved manifest, ECR and the known-good record. No pending deployment. |

All five applications share the immutable ECR tag `git-f4fe9fa044d8a766c2fd160e9f3a1092828221d4`. Each row identifies the digest in that component's own repository.

| Component | Manifest digest pinned in PROD | Ready replicas |
| --- | --- | ---: |
| frontend | `sha256:23fdfb00e3fee91591d8bffdc196e9542afe5c56175d292817849a51c17ba8d0` | 2 |
| user-service | `sha256:4388730d212228be62080dcd8dbafcc88992a138fc304451b7c9e5af01dcad45` | 2 |
| book-service | `sha256:239f2a22cb351719216de4e27776c24e22f7bf9c0a096cca4920b7d6a6714803` | 2 |
| loan-service | `sha256:cb7daa3a31466fc3a33207167ed7cc4ec164d82835c080e1ee00c445a3af8ac7` | 2 |
| notification-service | `sha256:58f16069d129ca15a982c28fa1078a0ed94daeefa37bbb74b41a07f6d37e8fdd` | 1 |

The loan exporter is a separate scheduled workload. Its changes alone do not qualify for automatic application CI.

## Runtime and delivery

- **DEV** uses a Vagrant Ubuntu 24.04 VM on VirtualBox. WSL hosts Prometheus and Grafana. DEV logs go to Loki. A private tunnel provides the PROD view.
- **PROD** runs on one Terraform-managed EC2 t3a.medium in us-east-2 with encrypted 30 GiB gp3 storage. K3s v1.35.10+k3s1 and Helm v3.22.1 run Traefik, five applications, PostgreSQL 17.12, MongoDB 8.0.40 and RabbitMQ 4.2.9. Office access uses restricted HTTP. There is no host-level redundancy.
- **Delivery** uses Jenkins 2.580.3, the [main poller](../jenkins/poll_main.py) and the [pipeline](../Jenkinsfile). Only qualifying main merges affecting the frontend or four API runtimes enqueue automatic builds. Tags and GitHub Releases are outside that path. Build #45 passed source and image gates, 198 tests and 15 DEV business checks. A named approver authorized the same digests for PROD via SSM.
- **Operational boundary**. The installed host guard matches the pre-[PR #66](https://github.com/talhasifat/libraflow/pull/66) implementation. The repository contains the revised exporter preflight. Do not assume that guard change is active. Check exporter activity, pending state and protected history before another promotion. Never bypass a guard.

## Verification record

| Area | Evidence and limits |
| --- | --- |
| Regression | [#660760](https://redmine.bjitgroup.com/issues/660760) recorded 274/274 at `6bf8ace` across application, exporter, Jenkins, data, handover and backup checks. This earlier suite is separate from #45. |
| Live check, Dec 24 | EC2 checks passed, eight workloads ready, four claims bound, five gateway routes ready and office frontend HTTP 200. Independent CloudWatch samples and heartbeat were current. All 17 alarms were OK. |
| Service level | [#660747](https://redmine.bjitgroup.com/issues/660747), Dec 22, 08:00 inclusive to 17:00 exclusive Dhaka. All five services passed the agreed office-hours targets of at least 99% readiness and p95 below 500 ms. 540 successful probes per service, 2,700 total, zero failed, missing or duplicate. Service p95 ranged from 27.391 to 34.818 ms. Full-day data is supplementary. This historical result does not guarantee coverage before today's 09:00 startup. |
| Backup | [#660760](https://redmine.bjitgroup.com/issues/660760) verified the Dec 23 scheduled 14:00 run in 16 seconds. On Dec 24 the 14:00 capture matched the live release, exact S3 version, SHA-256 and eight file checks. [PR #64](https://github.com/talhasifat/libraflow/pull/64) matches the installed timer. |
| Recovery | [Test report](07-recovery.md). Isolated data restore took 17.12 s. The [stateless pod exercise](https://redmine.bjitgroup.com/issues/660753) took 10.98 s with one HTTP 502 in 103 probes. Build #39 automatically rolled back in 5 min 41 s with 3,556/3,556 HTTP 200 responses. These are separate tests. |
| Reporting | [#660756](https://redmine.bjitgroup.com/issues/660756) passed 14 controlled cases. [#660757](https://redmine.bjitgroup.com/issues/660757) verified safe reruns and isolated reconstruction from retained raw input. Historical totals were 18 borrows and 11 returns across six activity dates. |
| Current dashboard | Databricks run `93952574612270` completed four tasks. The Dec 24 Gold read showed **19 borrows, 12 returns, net +7** across seven recorded dates through Dec 23. Refresh was Dec 24 at 10:31:16 Dhaka. Net activity does not measure outstanding loans. Missing dates are unknown. The [current dashboard export](assets/readme/libraflow-business-intelligence.lvdash.json) matches the workspace definition and the published revision was checked. The older infrastructure example has a different layout. |

## Cost and operating limits

AWS Cost Explorer at 15:04 Dhaka on Dec 24 showed **$7.41** in project-tagged unblended charges for Dec 1–23 UTC. All 23 days were estimates. Applying the [cost report assumptions](08-cost-report.md) gives **$10.05** for December (7.40635 + 3 operating days × 0.49228 + 8/31 × 4.5382), about **$0.05 above** the $10 allocation. This is a forecast, subject to adjustments and cleanup timing. A typical 20-day month models at $14.38. Stopping EC2 leaves storage and alarm costs.

- Scheduled operation is 09:00–18:30 Dhaka on the remaining enabled dates Dec 24, 28 and 29. Verify shutdown separately. No starts are scheduled Dec 25–27. Confirm the assigned demonstration slot before restart and complete authorized cleanup afterwards.
- Backups start at 09:15, 14:00 and 18:15. Daytime start gaps are 4 h 45 min and 4 h 15 min. The six-hour RPO is **not continuous**. Overnight and holiday gaps are 15 and 87 hours. About 15 minutes of final writes can be lost even with an on-time last snapshot. A missed backup increases exposure.
- **Security**. The instructor verbally accepted the residual database helper risk for project submission as reported by the project owner. PostgreSQL and MongoDB still include `gosu` with Go stdlib CVE-2025-68121. The reviewed identity-switching use showed no affected TLS session-resumption path. The images were not upgraded. Retain [security findings](security-verification.md), including supporting-image findings, for patch and restore testing before wider use.
- **Rebuild**. [Handover review](https://redmine.bjitgroup.com/issues/660761) recorded 23/25 complete, two partial, zero missing. Fresh backup installation and replacement-host enrollment need independent proof. [Recovery tooling](../scripts/prod_readiness.py) and isolated tests do not prove full host recovery. No timed replacement-host rebuild or full-service RTO is claimed. Respect [ADR 0029](adr/0029-rebuild-scope.md) and all instance bindings.

## Operator handover

Start with the [runbook](06-runbook.md), [architecture v4.1](architecture/LibraFlow_Architecture_v4.1.drawio.png), [technical specification](04-technical-specification.md) and [decision register](adr/README.md). The diagram and [checkpoint snapshot](checkpoint-04.md) predate the latest promotion, backup proof and risk decision. Use this declaration for current versions. Verify the signed promotion record and live digests before any future operation. Keep private evidence, slides and verification hashes in [Redmine](https://redmine.bjitgroup.com/issues/660765). Record shutdown and later cleanup separately under [#660766](https://redmine.bjitgroup.com/issues/660766).
