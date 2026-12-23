# ADR 0023 · Historical public HTTPS proposal

**Version 2.0 · 23 December 2026 · Reconciled from 8 Dec · Superseded by ADR 0025**

**Context.** The initial proposal contemplated public application access despite dynamic addressing and no assigned hostname.

**Options considered.** The original record compared a hostname with DNS validation, public listener validation and an IP certificate.

**Decision.** The historical plan held ingress closed during bootstrap and proposed an approved hostname, DNS updates and DNS-based certificate validation. [0025](0025-restrict-prod-application-ingress-to-office.md) superseded that release path.

**Reasons.** The proposed approach separated initial validation from application ingress and addressed changing IPs.

**Consequences.** No public HTTPS rollout is established. Do not use this record as authorization to issue a certificate, change DNS or open port 443. Use the [office security boundary](../security-verification.md).
