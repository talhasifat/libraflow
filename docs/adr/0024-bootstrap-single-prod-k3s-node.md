# ADR 0024 · Bootstrap one K3s node on EC2

**Version 2.0 · 23 December 2026 · Reconciled from 9 Dec · #660722–#660724 · Implemented**

**Context.** The assigned footprint allows one application host. Provisioning and storage must survive an ordinary power cycle.

**Options considered.** The earlier [001–005 records](../06_Decision_Records.md) compared manual provisioning, automated bootstrap and Kubernetes distributions. The node record documents no separate host trial.

**Decision.** Use the [Ohio Terraform root](../../infra/terraform/aws/prod/compute.tf), pinned Ubuntu 24.04, cloud-init, K3s, Helm and the ECR credential provider. Use standard credits, IMDSv2 and an encrypted 30 GiB gp3 disk. Verify privately before office access.

**Reasons.** One t3a.medium fits the assigned ceiling. Local storage and service startup avoid a second server.

**Consequences.** Monitor CPU credits, disk and headroom. Stop/start preserves the disk. Node loss requires external recovery. Follow [0029](0029-rebuild-scope.md) before any replacement.
