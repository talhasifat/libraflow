# ADR 0021 · Deploy with one Helm chart

**Version 2.0 · 23 December 2026 · Reconciled from 7 Dec · #660716 · Implemented**

**Context.** DEV and PROD need the same service names, migration logic and images with different capacity, storage, credentials and ingress.

**Options considered.** The original record compared Kustomize overlays, separate component releases and one chart with environment values.

**Decision.** Use the [LibraFlow chart](../../helm/libraflow) once per namespace. This supersedes ADR 005’s Kustomize choice. Keep platform namespaces, access and credentials outside the release. Use explicit Secret keys, retained store claims and Prisma and Alembic init containers.

**Reasons.** One release keeps wiring, schema validation and history together. Each workload remains independently addressable by digest.

**Consequences.** Review environment overrides and migration compatibility together. Rollback does not restore data. The original TLS expectation was superseded by [0025](0025-restrict-prod-application-ingress-to-office.md).
