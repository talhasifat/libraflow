# ADR 0025 · Restrict application ingress to the office

**Version 2.0 · 23 December 2026 · Reconciled from 9 Dec · #660722 and #660723 · Implemented HTTP path**

**Context.** Replace the public-access proposal with a restricted browser path while preserving private administration.

**Options considered.** The rollout record distinguished closed ingress, a static office probe, full office HTTP and a conditional office TLS route.

**Decision.** Supersede [0023](0023-release-public-prod-https-after-validation.md). The verified security group allows TCP 80 from two office IPv4 ranges. Traefik forwards to Frontend. Administration uses Session Manager. The instructor restriction excludes office certificates.

**Reasons.** Limit reachability to the approved network without opening administrative endpoints or requiring public DNS.

**Consequences.** HTTP lacks confidentiality and integrity. Use synthetic accounts. Check the current address after boot. Do not activate the older conditional TLS steps. Escalate unapproved access and follow [security operations](../06-runbook.md#security-response).
