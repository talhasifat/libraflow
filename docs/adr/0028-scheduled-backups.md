# ADR 0028 · Schedule PROD backups on the existing host

**Version 1.0 · 23 December 2026 · Implemented, scheduled receipt pending**

**Context.** [#660748](https://redmine.bjitgroup.com/issues/660748) introduced on-host scheduling on Dec 18. The shorter power calendar left only the 14:00 slot of 08:00, 14:00, 20:00 and 23:45 usable.

**Options considered.** The earlier record discarded custom SSM Automation and Scheduler backup resources in favor of systemd. Keeping the original timer and aligning it with the shorter workday were both discussed. Only the timing correction was authorized under [#660760](https://redmine.bjitgroup.com/issues/660760).

**Decision.** Retain the collector, locks, exporter checks, service, 12-minute timeout and workday list. Supersede the old times with 09:15, 14:00 and 18:15 Dhaka. Keep the 09:00 start and 18:30 stop independent. The existing constrained node role writes encrypted objects and checks the current version and SHA-256. Operator exact-version validation remains available. Lifecycle expiration stays disabled.

**Reasons.** Allow boot, preserve the existing midday point and take a final copy with 15 minutes before shutdown. No new infrastructure is needed.

**Consequences.** A missed slot need not replay. Intervals of 4h45m and 4h15m meet the proposed spacing during steady operation. Overnight and holiday gaps exceed six hours. Writes after capture remain exposed. The live timer and uncommitted patch match. The timer on main remains stale. [Installation gate, evidence and loss bounds](../07-recovery.md#backup-and-shutdown).
