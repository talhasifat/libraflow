# LibraFlow replacement recovery

## Verify the live host and rehearse locally

On the prepared Windows workstation, open PowerShell in the repository root and run the rehearsal.

~~~powershell
.\scripts\rebuild-prod.ps1 -Rehearse
~~~

Use `-Check` instead for live health and backup verification only. Add `-Report .\local-result.json` for a new private report file. Choose a fresh path outside Git for retained reports. Neither mode accepts deployment arguments. No arguments show an offline plan.

- Require a clean reviewed copy of main with this patch, Python 3.11+ with SQLite deserialize support, boto3, pywinpty, AWS CLI v2, Session Manager plugin and the authorized libraflow profile. The workstation uses Python 3.14, boto3 1.44.21 and pywinpty 3.1.2. The local older checkout can use a SHA-256 checked support snapshot of 26fcdc4 for these two modes only. The snapshot and dependencies are local and excluded from the ZIP.
- For rehearsal also require Helm 3.22.1 and local Docker Desktop context `desktop-linux` with approved cached `postgres:17-alpine`, `mongo:8.0` and `rabbitmq:4.2-alpine` images. Verify local image provenance before use. The existing verifier disables pulls and container networking, uses temporary storage and removes its own fixtures. Use a private encrypted workstation and keep reports internal.
- The script reads host health, revision and digest matches, timer and exporter state, recent CloudWatch samples, alarms, baseline counts and the journal receipt. It checks the pinned S3 version and all eight artifacts. Rehearsal renders both Helm stages locally using a placeholder broker IP and the captured image digests. It restores databases and RabbitMQ topology in disposable containers, checks the SQLite archive and compares five aggregate counts to the running host. Changes since capture can cause legitimate differences.
- PASS covers the named checks only. REVIEW requires investigating failed comparisons. BLOCKED means a prerequisite or validation failed. Preserve evidence and keep PROD running on either outcome. This does not measure EC2 rebuild time, restore RabbitMQ message bodies, certify row-level identity or prove Jenkins and Databricks cutover.

### Terraform safety finding on 24 December 2026

The active PROD root needs the private base, office and schedule inputs plus the approved backup bucket, host backup access, exporter IAM and readiness instance settings. Omitting these proposed removal of protected resources. Do not reuse the three variable files alone. Review `enable_backup_bucket`, `enable_backup_host_s3_access`, `enable_loan_export_iam` and `prod_readiness_instance_id` against actual ownership. Even with those inputs restored, the read-only preview proposed an EC2 replacement because of the launch-template version and metadata options. Stop and reconcile that drift before any apply. The root disk is deleted at termination. No approved replacement binding or new Jenkins baseline was created during this rehearsal.

## Separate real replacement procedure

Run on an authorized Windows operator workstation **after** Terraform and K3s provisioning. This is a fresh-target restore. It cannot reconstruct data if the backup, matching credentials, image digests or approved source were lost. It never runs Terraform apply or destroy.

### Preview

From the repository root in PowerShell, run the following for local instructions only.

```powershell
.\scripts\rebuild-prod.ps1
```

## Before any recovery

1. Obtain maintenance and recovery approval. Fence the old writers, exporter and release automation. Keep office access closed. Preserve the backup version, independent SHA-256 receipt, Terraform backend, ECR images, credential versions, known-good release and business baseline. Do not destroy a working host as a test.
2. Follow [replacement enrollment and PROD bootstrap](06-runbook.md#replacement-host-enrollment). This script checks the instance ID in the guard, guard installer, backup installer, backup provenance and readiness collector. **Current main still binds the original host.** A replacement needs a separately reviewed source revision, corresponding tests, IAM, SSM, Scheduler, K3s trust, broker and monitoring bindings. The script rejects the original host. Never edit bindings just to pass a check.
3. Use a clean, approved checkout including the scripts here and the existing restore verifier. Require Git, Python 3.11+ with SQLite deserialize support, AWS CLI v2 with the libraflow profile, initialized PROD Terraform state, kubectl, Helm 3.22.1 and Windows PowerShell. Use a private encrypted workstation and private temporary directory. Verify cloud-init, node pull access, network policy enforcement, encrypted storage, all eight matching SecureStrings and [exporter admission controls](loan-export.md). No application workloads, Secrets or retained volumes may exist on the target. Stop for separate review if disks survived.
4. Open the authorized SSM forward to K3s on 127.0.0.1 port 16443. Use an operator kubeconfig with the libraflow-prod-private context and embedded CA. Independently verify node and namespace UIDs and the SHA-256 of the decoded CA certificate file in the trusted SSM session.
5. Copy [the example](../scripts/rebuild-prod.example.json) outside Git. Fill in the reviewed commit, replacement identity, archive filename, S3 version, archive hash, exact collection counts from a verified isolated restore of that backup and nine approved digests. Use the signed release and approved recovery record. Match the store images to the versions used to capture the backup. The helper uses chart PROD replica counts and exporter settings from the checkout. Review these against the intended recovery release before authorizing it. No passwords, keys or tokens belong in the plan.

## Read-only preflight

```powershell
$recovery = @{
    Plan = Read-Host 'Private approved recovery JSON path'
    Kubeconfig = Read-Host 'Private operator kubeconfig path'
    ConfirmInstance = Read-Host 'Approved replacement EC2 instance ID'
}
.\scripts\rebuild-prod.ps1 @recovery
```

This reads AWS, Terraform outputs and Kubernetes, downloads one exact backup version to temporary storage and verifies the archive, eight artifacts and checkpoint. It lints and renders both charts locally. It makes no remote writes. Compare the reported capture and checkpoint dates against the approved recovery point. Stop on any mismatch.

## Authorized restore only

After a passing preflight and explicit authorization, run the following in the same interactive PowerShell session.

```powershell
.\scripts\rebuild-prod.ps1 @recovery -Execute
```

The first confirmation authorizes Kubernetes changes. Server-side dry runs precede Secret sync. Helm installs the three stores, network policies and four claims. The script restores PostgreSQL with owner and grant semantics, MongoDB and RabbitMQ topology. A network-isolated temporary pod verifies the new SQLite file and terminates. The completed pod and deny policy remain for review.

**At the second prompt**, keep the session open. Independently check the [recovery report](07-recovery.md#rebuild-and-restore-in-order), application grants, schema versions, record relationships, notifications, pending outbox, PVC identities and exporter destination. RabbitMQ message bodies are absent. Only approve the second prompt when migrations, outbox publishing and consumers can safely start. The script upgrades the same Helm release, checks five ready deployments and service endpoints and leaves ingress disabled and the exporter suspended.

**On any stop**, preserve the isolated target. A new invocation refuses an occupied namespace. Do not force adoption, delete claims, reset Helm history or rerun against partially restored data. Have the recovery owner review the failed stage and authorize continuation separately. Subprocess output is suppressed to protect credentials.

## Cutover is separate

- Verify business reads, migration outcomes, scoped credentials and losses against the selected baseline. Restore the read-only exporter login, grants, connection Secret and broker separately. Confirm the checkpoint date and reconcile retained raw objects before resuming scheduled export.
- Reinstall and validate the approved backup timer, CloudWatch, logging, alarms and monitoring connectivity against the replacement. Verify a backup independently.
- Require the approved Jenkins baseline and verifier for this actual release. Review office ingress and smoke tests before reopening traffic. Record recovery time and observed loss. A passing script run alone does not prove end-to-end recovery.

Offline regression checks use a real local Helm render and SQLite copy, with simulated remote calls. Run `python -B scripts/test_rebuild_prod.py` from the complete checkout with the pinned Helm on PATH.
