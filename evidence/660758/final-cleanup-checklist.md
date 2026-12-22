# Presentation restart, shutdown and final cleanup

LibraFlow · #660758 · Reviewed December 22, 2026 · All operating times Asia/Dhaka

These are handover instructions. The December 22 verification used read-only AWS calls. Record actual times, the reviewer, resource identifiers, results and exceptions when executing this checklist. Keep secrets and personal data out of evidence.

## Before the presentation

- [ ] Confirm the review time and approved operating window with the lead. The final automatic start is December 29 at 07:45. The last stop is **December 30 at 00:00**. The calendar has no December 30 startup or later stop. Assign an operator to start the node before the demo and close it after review. If a review overlaps any scheduled stop, arrange the approved schedule exception in advance. [Scheduler inventory](lifecycle-schedules.json)
- [ ] Verify the assigned account, region and node against the protected PROD state and [inventory](resource-inventory.json). Use the authorized profile. For the approved presentation restart only, run the following in PowerShell. The state guard starts only a stopped instance. A node already running proceeds to status checks.

```powershell
$awsScope = @('--profile','libraflow','--region','us-east-2')
$nodeId = 'i-0f1a37f32f9de0575'
$nodeState = aws ec2 describe-instances @awsScope --instance-ids $nodeId --query 'Reservations[0].Instances[0].State.Name' --output text
if ($LASTEXITCODE -ne 0) { throw 'Cannot establish node state' }
if ($nodeState -eq 'stopped') {
    aws ec2 start-instances @awsScope --instance-ids $nodeId
    if ($LASTEXITCODE -ne 0) { throw 'Startup failed' }
} elseif ($nodeState -notin @('pending','running')) {
    throw "Review node state $nodeState before proceeding"
}
aws ec2 wait instance-status-ok @awsScope --instance-ids $nodeId
if ($LASTEXITCODE -ne 0) { throw 'Check EC2 health before proceeding' }
aws ec2 describe-instances @awsScope --instance-ids $nodeId --query 'Reservations[0].Instances[0].[State.Name,PublicIpAddress]' --output table
aws ssm start-session @awsScope --target $nodeId
```

- [ ] Use the newly discovered public address with the existing office allowlist. In Session Manager, check `sudo k3s kubectl get nodes`, `sudo k3s kubectl -n libraflow-prod get deploy,sts,pvc,ingress` and `sudo k3s kubectl -n libraflow-prod get cronjob,jobs`. Require a Ready node, five deployments and three stores at desired replicas, four Bound claims and healthy ingress. Check the catalog and an authorized login from the approved network. Stop the demo sequence and investigate discrepancies using the [operations runbook](../../docs/06-runbook.md).
- [ ] Check fresh host and service readiness in CloudWatch, all 17 alarm states, and the Grafana reporting range. Confirm CP3 evidence is preserved. Verify the most recent sealed backup, matching S3 version, exporter checkpoint, four successful Databricks tasks and [published dashboard](https://dbc-c1a34bef-fdf6.cloud.databricks.com/dashboardsv3/01f1fa9cd92e15c28a901e091c300903/published). Reconcile against the latest completed run.
- [ ] Account for the 10:30 weekday loan export if the presentation runs across it. The backup timer ends December 29 and does not cover December 30. Capture an approved final backup using the existing process if the demo changes data. Verify the off-node copy before releasing the node. [Timer and workload observations](prod-readback.json) · [Recovery limits](../../docs/backup-recovery.md#recovery-and-retention)

## Shutdown after review

- [ ] Wait for review completion and lead confirmation. Save the presentation evidence, final release identifiers, CP3 measurement, billing snapshot and recovery receipts outside resources scheduled for removal. Confirm the final backup checksum, outstanding exports, queues, deployments and Databricks runs. The midnight stop is independent of backup success.
- [ ] For a temporary close, confirm when the node should next start. After the handover demo there is no further automatic start. With the verified PowerShell variables above, exit Session Manager and run `aws ec2 stop-instances @awsScope --instance-ids $nodeId` once. Check its return code, then run `aws ec2 wait instance-stopped @awsScope --instance-ids $nodeId`. Verify stopped state and the CloudTrail event. Record who owns retained storage, alarm charges and the next billing check. A stopped instance retains the root disk. Termination deletes this node's root disk.

## Final removal after explicit authorization

- [ ] Obtain approval identifying the project resources, data disposition and cleanup window. Check the account, Ohio region, tags, instance ID, repository owners and Terraform workspaces. Protect state and approved backups until all dependent resources have been accounted for. Preserve shared BJIT resources and the shared permissions boundary.
- [ ] Freeze project CI/CD and exporters, confirm CP3 collection has finished, and retire the project's remaining scheduler targets and backup timer. Check for active writers and in-flight operations. Capture a private final state backup. Check the actual state lists against live resources, including independent CP3 alarms and resources outside the Story checkout.
- [ ] Capture the last dashboard and report. After data release approval, retire project-owned Databricks jobs, dashboard, notebooks, tables and volume files. Revoke project-specific tokens and integrations after their last use. Retain evidence outside the workspace. Close project tunnels and retire dedicated DEV and monitoring resources only after their evidence is secured.
- [ ] Review destruction plans separately for each [Terraform state owner](../../infra/terraform/aws/README.md). Use the protected input files and current backend. Inspect `terraform state list` and a saved `terraform plan -destroy` for the intended root and workspace. Check every planned address before any approved apply. Resolve drift, unexpected resources or protection failures before proceeding.
- [ ] Retire dedicated application credentials, CI publisher and DEV pull access, including their separately managed keys. Keep operator and backend access until verification finishes. Remove the approved ECR images before repository deletion because `force_delete=false`. Retire project alarms, SNS subscriptions and topic, log groups, project Parameter Store entries, the instance and its profile, roles, scoped policies and network resources in dependency order. Reconcile each against its managing state or documented external owner.
- [ ] Handle backup and raw buckets separately. The PROD backup bucket, raw-data root and bootstrap state bucket use deletion protection. A reviewed change to the protection and explicit data release are prerequisites for removal. If retention is required, record the handover owner, cost and review date. For approved removal, account for all versions, delete markers and incomplete uploads. Emptying only current keys leaves older versions. Recheck the approved state plan after changes. [S3 version handling](https://docs.aws.amazon.com/AmazonS3/latest/userguide/DeletingObjectVersions.html)
- [ ] Remove the dedicated backend **last**, after PROD, CI and DEV remote states have finished and locks are released. Confirm custody of required state evidence and local bootstrap state. Handle backend versions under the same data approval. Keep the executing identity until verification is complete.
- [ ] Re-inventory EC2, disks, snapshots, public addresses, network resources, ECR, all three S3 buckets, schedules, CloudWatch, SNS, parameters, dedicated IAM access and Databricks. Compare with the [December 22 inventory](resource-inventory.json) and [retention readback](retention-verification.json). Save the final results, approved exceptions and follow-up owner. Recheck Cost Explorer after charges settle and reconcile late usage before declaring cleanup complete.
