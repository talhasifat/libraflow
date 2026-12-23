# ADR 0022 · Separate Terraform state ownership

**Version 2.0 · 23 December 2026 · Reconciled from 8 Dec · #660719 · Original proposal implemented in the repository**

**Context.** The existing raw bucket had its own state and retention needs. The PROD backend requires a state bucket before initialization.

**Options considered.** Extend the raw root, keep all state local, or bootstrap the remote backend independently.

**Decision.** Keep the raw and bootstrap roots separate with protected local state. Use the remote S3 backend with locking for PROD. CI publisher and DEV pull access now have distinct keys. See the [five state owners](../../infra/terraform/aws/README.md).

**Reasons.** Infrastructure work must preserve retained data and avoid taking ownership of existing buckets twice.

**Consequences.** Restore the correct state and workspace before planning. A clone alone does not recover state. Keep backend access until all dependent resources have been reconciled.
