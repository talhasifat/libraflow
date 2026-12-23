# Checkpoint 4 engineering evidence

**Version 1.0 · 23 December 2026 · Review draft · [#660761](https://redmine.bjitgroup.com/issues/660761)**

[Documentation index](README.md) · [Final specification](04-technical-specification.md) · [Decisions](adr/README.md) · [Runbook](06-runbook.md) · [Recovery](07-recovery.md) · [Costs](08-cost-report.md)

This repository page is the proposed checkpoint entry. The [Redmine wiki](https://redmine.bjitgroup.com/projects/ysd_b6_devops_final_project_trainee_30260/wiki) had no Week 4 page at inspection. Publish links only after review. Freeze is Dec 24 at 17:00 Asia/Dhaka. Release declaration, tag and slides are separate [#660762](https://redmine.bjitgroup.com/issues/660762) work.

| Proof | Dated result | Source and boundary |
|---|---|---|
| Delivery, MH01–04 | Dec 23 review of Build 40, commit `44e1a97`, PROD revision 37. DEV 8/8 and PROD 12/12 including stores. | [Promotion](https://redmine.bjitgroup.com/issues/660743#change-1740392) · [Rollback](https://redmine.bjitgroup.com/issues/660747#change-1740243) · [Rebuild review](../evidence/663647/reproducibility-validation.json). A clean rebuild remains untimed. |
| Monitoring, MH05 | Dec 22 office PASS, 2,700/2,700. Longer 975-minute window supplementary only. Dec 23, 17 alarms OK at review. | [Verified export](https://redmine.bjitgroup.com/attachments/231347) · [Alert test](https://redmine.bjitgroup.com/issues/660744#change-1739807) · [Per-service results](06-runbook.md#office-hours-slo) |
| Recovery, MH06 | Dec 21 isolated data recovery 17.12 s. Book pod replacement 10.98 s with one HTTP 502. | [Restore](https://redmine.bjitgroup.com/attachments/230802) · [Pod](https://redmine.bjitgroup.com/attachments/230810) · [Calendar gap and timer guard](07-recovery.md#backup-and-shutdown) |
| Security, MH07 | App gates passed. PostgreSQL and MongoDB findings still need disposition. | [Review](security-verification.md) · [#660754](https://redmine.bjitgroup.com/issues/660754) |
| Reports, MH08 | Dec 22 reruns preserved 18 loans and 18/11 event totals. Dec 23 run `276091721736930` completed 4/4 for a zero-row Dec 22 file. | [Quality and notifications](../evidence/660756/README.md) · [Rebuild](https://redmine.bjitgroup.com/attachments/231086) · [Operator steps](06-runbook.md#reporting-operations) |
| Cost, MH09 | Dec 23 snapshot $6.78 through Dec 22 UTC. Further charges expected. | [Updated model](08-cost-report.md) · [Prior inventory](https://redmine.bjitgroup.com/issues/660758) |
| Handover, MH10 | Reviewed against main `6bf8ace`, including [PR 60](https://github.com/talhasifat/libraflow/pull/60). | [Independent operator entry point](06-runbook.md#daily-start) · [Unresolved rebuild assumptions](adr/0029-rebuild-scope.md) |

**Evidence status.** Dec 23 results were read from the checksummed [#660760](https://redmine.bjitgroup.com/issues/660760) review package. The task was In Progress and that package was still local. The ZIP SHA-256 is `a72377f6ba823abadecc2c41ecb1c3e7e9e5448da4cc9ad820868a3f9ddc2269`. Its 274/274 local tests include 17 API, 25 exporter, 194 Jenkins, 14 data-quality, eight handover and 16 backup checks. These results do not establish a new Jenkins deployment.

**Before sign-off.** Reconcile the separate uncommitted timer patch, actual scheduled receipt and database risk decision. Confirm the protected release, shutdown guard compatibility and recovery inputs. Record the lead decision on the timed rebuild alternative. Confirm the presentation slot and budget. Publish the approved evidence references separately.
