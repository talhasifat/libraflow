# Decision register

**Version 2.0 · 23 December 2026 · Document 5**

The [dated decisions and CD amendments](../06_Decision_Records.md) preserve the original alternatives. The table below records the current outcome against the deployed design. It supersedes incompatible planning statements only. [Implementation](../04-technical-specification.md) · [Operating limits](../checkpoint-04.md)

| Context | Options on record | Decision | Reason | Consequence and status |
|---|---|---|---|---|
| 001–004 · Repeatable hosts and low-cost administration | Manual setup, WSL or VM. Private NAT or public subnet. SSH or SSM | Vagrant DEV, Terraform plus cloud-init PROD, one public subnet and private SSM administration | Reproduce the assigned footprint within one EC2 allowance | Recover state, pinned inputs and credentials separately. Public HTTP is restricted to office addresses. |
| 005, 008–009 · Cluster sizing and release configuration | Kubeadm, EKS, K3s. Original Kustomize plan and later Helm implementation | K3s with [one Helm chart](../../helm/libraflow) and per-environment values | Preserve the recorded K3s footprint and deploy a versioned release with history | Kustomize is superseded. The early all-services redundancy target is superseded by four double replicas and one Notification replica in PROD. Local PVs share one host. |
| 006–007, 016 · Approval and image identity | Separate pipelines, webhook or private polling. Earlier six-component pipeline and current five-app trigger | Poll qualifying main merges, scan and publish immutable ECR candidates, require DEV smoke and signed human approval of the same five digests | Preserve reviewed provenance and avoid unrelated builds | [Poller](../../jenkins/poll_main.py) supersedes the earlier automatic selection. Exporter delivery is separate. A build manifest can include the exporter. Keep the five deployed app digests distinct. |
| 007 CD-06 through CD-09 · Failed deployment | Automatic verified recovery and authorized manual recovery after ambiguous failure both occurred | Guard restores a verified release on eligible failure. Stop on uncertain state | Avoid competing writers and restoring unknown content | Reconcile receipts, protected revision and platform health. [Build 39 and earlier exceptions](../07-recovery.md#recovery-tests) show why a failed build needs a separate recovery verdict. |
| 010 · Least access | Shared broad access or scoped identities | Separate push, pull and operator grants, private API, NetworkPolicies and SecureStrings | Constrain credential and network reach | HTTP remains exposed to interception within the approved boundary. [Risk review](../security-verification.md) remains necessary. |
| 011 · Workstation visibility and independent alerts | Local stack and independent AWS path | [0026](0026-verify-monitoring-and-retain-prod-logs.md) and [0027](0027-prod-readiness-cloudwatch.md) coexist | Separate operator diagnosis from acceptance evidence | A tunnel failure can hide a healthy service. Office hours govern the SLO. |
| 012, 014 · Data protection and cost | Always on, manual power or scheduled actions. Local copies or versioned S3 | Finite one-shot start and stop calendar with [0028](0028-scheduled-backups.md) | Limit usage while retaining external recovery points | Current 09:00–18:30 days supersede midnight shutdown. Stops are independent of backups and alarms. Review [cost](../08-cost-report.md) and off-hours exposure. |
| 013, 017–019 · Report recovery | Direct volume test, S3 pull or external dual delivery | Read closed dates, retain immutable S3 JSONL, externally push checked bytes, merge Silver and recompute Gold | Free Edition access constraints and late returns require reproducible inputs and stable keys | Protect checkpoint and raw history. Verify event totals separately from row counts. Use [isolated backfill](../../infra/databricks/README.md#isolated-replay-from-retained-s3-versions). |
| Recovery proof | See [0029](0029-rebuild-scope.md) | Separate faults, data recovery and reproducibility | Avoid replacing the only live host as a test | Full replacement elapsed time is unknown. |

ADRs 015 and 020 retain the original reporting and closure conventions. Historical evidence is dated. Current acceptance and open items are tracked separately.

## Earlier records recovered for handover

The originals were available locally and absent from the reviewed main revision. These dated summaries preserve the choices and identify superseded instructions.

- [0021 · Deploy with one Helm chart](0021-use-one-helm-chart.md)
- [0022 · Separate Terraform state ownership](0022-isolate-aws-foundation-state.md)
- [0023 · Historical public HTTPS proposal](0023-release-public-prod-https-after-validation.md)
- [0024 · Bootstrap one K3s node on EC2](0024-bootstrap-single-prod-k3s-node.md)
- [0025 · Restrict application ingress to the office](0025-restrict-prod-application-ingress-to-office.md)
