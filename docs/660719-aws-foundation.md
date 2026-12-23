# LibraFlow infrastructure and handover guide

**Version 2.0 | 23 December 2026 | Ohio (`us-east-2`) | Asia/Dhaka**

## Build order and ownership

1. Check out one reviewed revision. Use Linux or WSL with LF shell scripts. Obtain authorized access to the assigned BJIT account with MFA, the verified permissions boundary, private state and backups, approved office CIDRs, Parameter Store paths, ECR digests and the workspace. Obtain credentials separately. Verify account, caller, region and permissions before any connected action. Use Session Manager for administration. Keep inbound SSH, K3s, database and monitoring ports closed to the public.
2. Use Terraform 1.10 or newer within the constraints of each root and the committed locks. See the [five roots](../infra/terraform/aws/README.md). Recover the raw and bootstrap local state from their custodians. The existing state bucket is shared by three separate keys for PROD, the CI publisher and DEV pull access. Never use an empty state against existing resources. For a genuinely new installation create the approved backend first, then establish the raw bucket, PROD resources and separately scoped registry identities. Verify ownership before import or state recovery.
3. Follow the [rebuild runbook](06-runbook.md) for Ubuntu, K3s, Secret references, persistent volumes, pinned application images, migrations, Helm and smoke checks. [Jenkins](../jenkins/README.md) needs protected credentials, a trusted main revision, an approved deployment authority record and a reviewed polling baseline. Keep the exporter suspended until [workspace setup](../infra/databricks/README.md) and [export verification](loan-export.md) are complete.
4. Install the [private monitoring stack](../monitoring/README.md) and [backup collector](07-recovery.md) under separate change approval. Verify the [readiness decision](adr/0027-prod-readiness-cloudwatch.md), [backup decision](adr/0028-scheduled-backups.md) and [cost assumptions](cost-report.md) before scheduling. A clean clone does not supply production data, protected inputs, cloud state, historical metrics or signed approvals.

## Inputs for an authorized operator

- Copy the raw and bootstrap `terraform.tfvars.example` templates privately for their respective state owners. In `prod/`, derive protected `backend.hcl`, `terraform.tfvars` and `schedule.tfvars` from the adjacent examples. Match the account, state bucket and existing workspace. Confirm VPC and subnet ranges against all reservations, AZ, AMI, boundary ARN and authorized office IP ranges. Enable only approved office HTTP. Keep HTTPS disabled under the instructor restriction.
- Preserve all enabled features when reviewing the existing stack. Set `monitoring_enabled`, `enable_loan_export_iam`, `enable_backup_bucket` and `enable_backup_host_s3_access` to true. Supply the privately confirmed SNS email and the tagged `prod_readiness_instance_id`. Keep the calendar enabled and individual key overrides empty for all 25 actions. Pass the schedule explicitly with `-var-file=schedule.tfvars`. Include all existing protected overlays exactly once. A fresh deployment needs the assigned instance identity before enabling its alarms. Review fixed account, host and bucket guards before any replacement. Never bypass them.
- Keep the instance role limited to the existing application permissions, the scoped backup object pattern and CloudWatch metric namespace. Verify both host alarms, 15 readiness alarms and confirmed SNS subscription. The six log groups retain seven days and five registries expire untagged images after 14 days. The raw, backup and state buckets retain versions without expiry. Preserve them through review.
- For disconnected validation configure a trusted provider mirror and use a fresh local data directory per root. Run `terraform init -backend=false -lockfile=readonly` and `terraform validate` within each root. In PROD run `terraform test -filter=prod.tftest.hcl` with the mock provider and no private inputs. These checks do not compare state or authorize a deployment.

## Provision the five roots

**Owner change, one root at a time.** Work in an access-controlled checkout with the assigned profile in us-east-2, Terraform 1.10–1.x and the committed locks. Run `aws sts get-caller-identity` first. The two registry roots pin the account, boundary and bucket. Stop on mismatch. Keep state, plans and populated inputs private. On recovery, restore both local states first and check all three remote keys and workspaces against the custodian inventory. An empty listing for an existing stack is a stop condition.

| Order under `infra/terraform/aws` | State owner and inputs | Required handoff before continuing |
|---|---|---|
| 1. `bootstrap` | Backend custodian, local state and private `terraform.tfvars` | Verify `terraform output -raw state_bucket_name` in that root, versioning, encryption, public access block and lock permissions. Give the bucket name and scoped access to the three remote owners. |
| 2. `.` | Raw data custodian, separate local state and private `terraform.tfvars` | Verify `terraform output -raw bucket_name`, region, versioning and data ownership. Preserve existing versions. Give the raw destination to the exporter owner. |
| 3. `prod` | Platform owner, `backend.hcl` and all approved overlays. Default key `libraflow/prod/terraform.tfstate` | Follow the [PROD sequence](06-runbook.md#prod). Verify outputs `network`, `ec2_identity`, `prod_node` and `ecr_repositories`. Hand off the verified node and five registries. |
| 4. `ci-publisher` | CI owner, embedded backend `libraflow/prod/ci-publisher.tfstate` | Check `aws_iam_user.ci_publisher` and its inline policy against [publisher scope](../jenkins/ecr-publisher-policy.json). |
| 5. `dev-ecr-pull` | DEV owner, embedded backend `libraflow/dev/dev-ecr-pull.tfstate` | Check `aws_iam_user.dev_pull` and [read scope](../jenkins/dev-ecr-pull-policy.json). Hand off through [DEV enrollment](dev-ecr-access.md). |

From each **non-PROD** root directory in Bash, use a different unused absolute `PLAN` path outside Git. The two local roots load `terraform.tfvars` automatically. The two identity roots read policy files from the full checkout. Confirm the displayed workspace before continuing. An absent first state is acceptable only after the owner confirms a genuinely empty target.

```bash
set -euo pipefail
: "${PLAN:?private new plan path}"
test ! -e "$PLAN"
terraform init -input=false -lockfile=readonly
terraform workspace show
terraform validate
```

Run `terraform state list` for existing state. Review `terraform plan -input=false -out="$PLAN"` and `terraform show "$PLAN"` privately. Stop for import conflicts, unexpected replacement, deletes, stale locks or drift. Only after approval for that exact plan run `terraform apply "$PLAN"`. Recheck `terraform state list` and the table outputs, then transfer custody of updated state or key, workspace and ownership record. No IAM access keys are issued by these identity roots. Use separate credential enrollment.

On a genuinely empty PROD installation keep office entry closed and `prod_readiness_instance_id = null` for the first plan. Use the approved calendar and monitoring, alert email, backup and exporter permissions. Confirm the tagged instance and SNS subscription. After collector enrollment, review a second complete PROD plan with that ID and enabled start/stop pairs. Require two host and fifteen readiness alarms on the correct dimensions. Never clear an existing binding to simulate first installation. A changed target requires [replacement review](06-runbook.md#replacement-host-enrollment).

## Verified December calendar

The 25 enabled one-shot schedules cover 12 starts, their 12 stops and the initial December 10 midnight stop. Starts on December 10, 11, 14, 15, 17, 18, 21 and 22 use 07:45. Through December 21 the stop is the following midnight. December 22 closes at 18:30. December 23, 24, 28 and 29 run 09:00 to 18:30. The five revised stop identifiers retain the next day's date to preserve ownership. Verify the actual expression, zone, target, role and disabled flexible window. Never infer the stop time from the identifier alone.

The shorter calendar leaves gaps in the supplementary CP3 window. The Dec 22 [office-hours result](06-runbook.md#office-hours-slo) remains valid for that day. The [installed timer](07-recovery.md#backup-and-shutdown) now fits the active hours. The patch is separate from main. Confirm the Dec 28 or 29 presentation slot. Arrange approved coverage outside these actions if needed. Keep the service available through review.
