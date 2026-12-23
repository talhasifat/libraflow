# ADR 0029 · Separate production fault testing from host replacement

**Version 1.0 · 23 December 2026 · Retrospective record of Dec 21 scope**

**Context.** PROD is one EC2 node with local persistent volumes. Replacing it can destroy the attached root disk. Release rollback, a pod fault and host loss have different recovery boundaries.

**Options considered.** [#660753 journal 1740442](https://redmine.bjitgroup.com/issues/660753#change-1740442) records the reduction from destructive PROD testing to one controlled application pod fault. [#663647 journal 1740834](https://redmine.bjitgroup.com/issues/663647#change-1740834) records a separate choice between another timed DEV build and reuse of Week 2 proof plus configuration review.

**Decision.** Exercise one stateless Book pod with a healthy peer, restore actual backups on isolated stores under [#660752](https://redmine.bjitgroup.com/issues/660752), and retain the [reproducibility review](../../evidence/663647/reproducibility-validation.json). This supersedes any plan to destroy or replace PROD for the drill. Keep a separately authorized [rebuild procedure](../06-runbook.md#rebuild-from-code) for actual loss.

**Reasons.** Maintain service and the single-instance constraint while measuring application and data recovery separately.

**Consequences.** [Tests](../07-recovery.md#recovery-tests) establish a 10.98 s replacement pod and a 17.12 s isolated restore. One catalog request returned 502. Neither test establishes end-to-end RTO, queue body recovery or full-host reproducibility. The requested timed clean rebuild remains outstanding. A resolved review ticket alone does not establish acceptance of substitute evidence.
