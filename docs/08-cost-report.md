# AWS cost and lifecycle report

**Version 2.0 · 23 December 2026 · USD · MH09 and MH10**

**$6.78 posted against a $10 allocation.** The current December model gives **$10.07** before unposted adjustments. Flag the potential overrun to the lead. A typical 20-workday month at the shorter hours is about **$14.38**. No cleanup has been performed as part of this review.

## Billing evidence

At 11:23 Dhaka on Dec 23, Cost Explorer reported **$6.7809806750** for Dec 1 through Dec 22 UTC. All 22 daily rows were marked estimated. The daily sum matched the service sum. These are posted charges subject to revision. They exclude Dec 23 usage and may omit untagged or shared charges. The [Dec 22 snapshot](cost-report.md) showed $6.3872227754 for Dec 1–21. That same period now totals $6.4102755451. Dec 22 adds $0.3707051299.

| AWS service | Posted USD | Driver |
|---|---:|---|
| EC2 compute | 5.0635502551 | One Ohio t3a.medium, standard credits |
| EC2 Other | 1.0129343573 | Encrypted 30 GiB gp3 root volume and related usage |
| VPC | 0.6800277900 | In-use public IPv4 |
| ECR | 0.0225381680 | Five app repositories |
| S3 | 0.0018247785 | State, backup and raw buckets, versions and requests |
| CloudWatch | 0.0001053261 | Attributed log and monitoring usage |
| SNS | 0.0000000000 | Alert notification usage under the applied filters |

**Read, Bash with authorized billing visibility.** Use the billing endpoint for Cost Explorer, with no region filter on costs. The deployed project region is us-east-2. Run from a private directory. Sum UnblendedCost per service over all daily groups. The end date is exclusive. Check for pagination and Estimated flags. Recheck twice weekly and after delayed postings.

```bash
aws ce get-cost-and-usage --profile libraflow --region us-east-1 \
  --time-period Start=2026-12-01,End=2026-12-23 --granularity DAILY \
  --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE \
  --filter '{"And":[{"Tags":{"Key":"Owner","Values":["trainee-30260"]}},{"Tags":{"Key":"Project","Values":["libraflow"]}}]}' \
  --output json
```

## Planning model

Use the [Dec 22 inventory, rates and usage assumptions](https://redmine.bjitgroup.com/attachments/231122) and [component calculations](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/cost-and-schedule-checks.json). These are arithmetic scenarios, separate from billing. The scoped AWS forecast was unavailable at the prior review.

- **Active hours.** 09:00–18:30 Asia/Dhaka on Dec 23, 24, 28 and 29. Each day costs 9.5 × ($0.0376 compute + $0.005 IPv4) = $0.4047 before telemetry. The Dec 22 stop is already in the measured period. The earlier 16.25-hour window would add 6.75 hours, or $0.28755 per full day.
- **Retained footprint.** Roughly $4.5382 per 31-day month even with no runtime. gp3 $2.40, ECR $0.43693 using a 4.369 GB image-size proxy, S3 $0.00007 at the observed footprint, log storage $0.00122 and 17 standard alarms $1.70. Shared layers, version growth and log expiry affect this proxy.
- **Activity.** Allow 19 custom series × $0.30 × 10 touched reporting hours per workday / 744 monthly hours, plus $0.01097 per workday for logs (87,734,863 bytes over four days at $0.50/GB). No free-tier deduction. Excludes variable transfer, requests, additional notifications, taxes, shared services and any extra presentation runtime. Databricks Free Edition is outside this AWS view.

| Scenario | Calculation, rounded inputs | USD |
|---|---|---:|
| December outlook | 6.78098 + 4 × (0.4047 + 0.07661 + 0.01097) + 9/31 × 4.5382 | 10.07 |
| 12 workdays at current settings | 12 × 0.49228 + 4.5382 | 10.45 |
| 20 workdays at current settings | 20 × 0.49228 + 4.5382 | 14.38 |

The [calendar](660719-aws-foundation.md) excludes holidays. The single node avoids a second VM, load balancer, NAT gateway and reserved public address. Six log groups retain seven days. ECR removes untagged images after 14 days from push. All three buckets are versioned without lifecycle expiration. The proposed backup expiry needs a separate decision. Stopping EC2 leaves persistent resources and configured alarms billable. The $10 allocation is a planning limit. No matching automated budget was evidenced.

## Final cleanup

**Destructive, only after presentation review and explicit approval.** The [original checklist](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/final-cleanup-checklist.md) predates the shorter hours. Use the [current stop procedure](06-runbook.md#end-of-day).

1. Record the review release, final backup receipt, retained raw versions, recovery obligations and data owner. Preserve the evidence required for submission. Stop if retention authority or ownership is unclear.
2. Have the owner disable automatic starts, writes, jobs and integrations after review. Revoke temporary identities. Compare the five [Terraform state owners](../infra/terraform/aws/README.md) with the resource inventory. Review saved destruction plans for each owner and exclude shared resources.
3. Remove only approved resources in dependency order. Verify schedules, compute, disks, snapshots, addresses, ECR, log groups, alarms, SNS, identities, network and parameters. Retain backups and raw versions until explicit disposition. Review noncurrent versions, delete markers and multipart uploads separately. Keep state and the backend until dependent roots are reconciled.
4. Re-inventory by tag and prefix, document any retained exception with owner and cost, then check Cost Explorer after billing settles. Submit timestamped cleanup proof and reflection on presentation day. A stopped EC2 instance alone is insufficient proof.

### Disposal checks by owner

Use the same account, region, workspace and inputs as [provisioning](660719-aws-foundation.md#provision-the-five-roots). Take a private before/after inventory using both Terraform state and the service APIs. Record resource IDs, disposition, owner and expected residual charge. Verify the final archive version, checksums, raw manifest, billing record and sanitized submission evidence in approved storage independent of the removal scope. Confirm retention, restore access and custody before revoking credentials.

| Order | Read-only checks and decision |
|---|---|
| Stop new activity | Check `aws scheduler list-schedules --group-name default` and each project target, Jenkins polling, exporter Jobs, Databricks runs and active writers. Require the owner's disablement receipt, idle writers and verified final backup. Keep operator access for verification. |
| CI and DEV identities | For each dedicated user check `aws iam list-access-keys --user-name "$USER_NAME"`, inline and attached policies. Revoke dependent GitHub keys, tokens and scoped credentials under approval. Reconcile `ci-publisher` and `dev-ecr-pull` separately. Leave shared IAM boundaries untouched. |
| PROD resources | Compare `aws ec2 describe-instances`, `describe-volumes`, `describe-snapshots --owner-ids self`, `describe-addresses` and `describe-network-interfaces` against captured IDs. Check launch templates, gateways, routes, subnet, security groups and VPC. Inspect `aws ecr describe-repositories` and image digests before releasing rollback images. Reconcile CloudWatch alarms and log groups, SNS subscriptions and topic, Scheduler, SSM parameter metadata, instance profiles, roles and any remaining integrations. Check Databricks job, dashboard, warehouse and retained volume separately. |
| Storage and state last | For each assigned backup, raw and backend bucket inspect `aws s3api get-bucket-versioning --bucket "$BUCKET"`, `list-object-versions` and `list-multipart-uploads` with the same bucket. Include noncurrent versions, delete markers, retention and legal holds. Confirm all three remote keys have finished, no active locks remain and both local state custodians have receipts. |

For each authorized root review `terraform state list`, then a private `terraform plan -destroy -out="$PLAN"` with the same required variable files (including PROD schedule and overlays). Review `terraform show "$PLAN"` before any separate approval. A retained object in scope, a shared dependency or a protection error blocks that plan. The [raw module](../infra/terraform/aws/modules/s3-raw/main.tf) also protects the PROD backup bucket. It and the [state bucket](../infra/terraform/aws/bootstrap/state.tf) enforce `prevent_destroy`. Preserve the owning states and obtain an owner-reviewed retention or decommission change. Never disable protection, detach state or empty buckets to make a plan pass. Only the designated owner may apply an approved saved plan. Repeat the inventory and [billing check](#billing-evidence) after settlement. Unexplained residual resources or missing evidence keep cleanup open.
