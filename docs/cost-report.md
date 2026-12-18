# LibraFlow AWS cost report

Version 0.3 | 2026-12-18 | Redmine #660741 and #660732 | MH09

## December 18 checkpoint readback

Cost Explorer returned **USD 4.4005384685** estimated unblended cost for December 1–17 UTC with the trainee Owner tag filter. That is about **44.0%** of the USD 10 allocation, leaving **USD 5.60** against currently attributed charges. The December 15 query also filtered on the Project tag, so compare the two as scoped readbacks. The earlier schedule model of USD 10.90 warrants lead review. The two five-minute alarms add an estimated USD 0.20/month before applicable allowances and SNS usage.

CloudTrail confirmed the Victory Day stop at 00:00:10 on December 16 and next start at 07:45:25 on December 17. It confirmed December 18 stop at 00:00:44 and start at 07:45:30. The next stop is scheduled for December 19 at 00:00 and the next start for December 21 at 07:45, all in Dhaka. The weekend stop needs a readback after it occurs. [Checkpoint readback](https://redmine.bjitgroup.com/attachments/229761)

## December 1–15, 2026 · reported month-to-date charges

Cost Explorer returned **USD 3.0842105629** in unblended charges at **21:02 Asia/Dhaka on December 15** for `Owner=trainee-30260` and `Project=libraflow`. The query covers December 1–15 UTC, with December 16 exclusive. AWS flagged **all 102 returned usage rows as estimated**. These are reported charges to date. The December 15 UTC data is partial and the bill can still change. Access to cost-allocation tag activation returned `AccessDeniedException`, so this view cannot establish full attribution or quantify untagged charges. [Cost Explorer extract](../evidence/660741/01-cost-explorer.json) · [AWS GetCostAndUsage](https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_GetCostAndUsage.html)

| Service | Reported USD | Main usage |
| --- | ---: | --- |
| EC2 Compute | 2.3190740000 | Ohio Linux `t3a.medium` runtime |
| EC2 - Other | 0.4419430516 | gp3 storage and small data transfer charges |
| Amazon VPC | 0.3148013950 | In-use public IPv4 hours |
| Private ECR | 0.0071910965 | Registry storage |
| Amazon S3 | 0.0012010198 | Requests and small storage charges |
| **Total** | **3.0842105629** | **No other nonzero services in the tagged extract** |

**Budget.** Reported charges are **30.84%** of the documented **USD 10** allocation, leaving **USD 6.92** against the currently attributed MTD charges. AWS Budgets listing succeeded and returned no budget identifiable as LibraFlow or trainee 30260 by name or cost filter. There is no verified project budget threshold, forecast, or alert in AWS Budgets. [Billing and budget readback](../evidence/660741/01-cost-explorer.json) · [Approved allocation](LIBRAFLOW_MASTER_CONTEXT.md#1-project-overview)

## December 15 · billable resource review

| Resource | Observed scope |
| --- | --- |
| EC2 and networking | One standard-credit `t3a.medium`. Its public IPv4 was active and dynamically assigned. No attached or project-tagged Elastic IP, assigned-VPC NAT gateway, or assigned-VPC load balancer was found. |
| EBS | One attached encrypted 30 GiB gp3 root disk at baseline 3,000 IOPS and 125 MiB/s. No tagged project snapshots or account-owned snapshots of this volume were found. The volume remains billable during shutdown. |
| ECR | Five repositories with 37 image records, including 16 untagged records. Summed metadata is 1,909,413,853 bytes. The size counts shared layers more than once and is a storage proxy. |
| S3 | The three private project buckets hold 67 versions totaling 1,316,183 bytes across IaC state, raw data and backups. Object storage, versions and requests remain billable through the holiday. |
| Monitoring | EC2 detailed monitoring is disabled. Basic EC2 metrics were visible. The scoped scan found no project CloudWatch log groups, metric alarms, dashboards or SNS topics. The tagged bill had no nonzero CloudWatch, SNS, Scheduler or SSM line. The seven-day CloudWatch log-retention requirement remains open. |

The service bill and live scoped inventory showed no unexpected charge category. Coverage is limited to the tagged Cost Explorer view and the assigned or project-scoped resources checked. [AWS resource inventory](../evidence/660741/02-resource-inventory.json) · [S3 version and control inventory](../evidence/660741/04-s3-backups-and-delivery.json)

## December 1–11, 2026 · observed AWS charges

Cost Explorer returned **USD 1.4761624626** in unblended charges for `Owner=trainee-30260` and `Project=libraflow` at 17:50 Asia/Dhaka on December 11. The API window was December 1 inclusive through December 12 exclusive in UTC. AWS marked all 64 returned usage rows as estimated. The current day's billing is incomplete. The profile could read tagged cost rows but received `AccessDeniedException` for cost-allocation tag activation status, so full attribution remains unverified. [Scoped billing extract](../evidence/week-02/day-05/weekend-operations/02-cost-explorer.json) · [AWS Cost Explorer refresh and access](https://docs.aws.amazon.com/cost-management/latest/userguide/ce-enable.html)

| Service | Reported USD | Main billed usage |
| --- | ---: | --- |
| EC2 Compute | 1.172023 | 31.170833 hours of Ohio Linux `t3a.medium` |
| EC2 - Other | 0.138715 | 1.733871 GB-month prorated gp3 usage, plus small transfer charges |
| Amazon VPC | 0.162221 | 32.444167 in-use public IPv4 hours |
| Private ECR | 0.002374 | 0.0237369 GB-month of registry storage |
| Amazon S3 | 0.000829 | 146 Tier 1 and 247 Tier 2 requests, plus small storage charges |
| **Total** | **1.476162** | No scoped Scheduler, SSM or CloudWatch charge rows in the snapshot |

Charge lines appear for UTC December 7–11. The CloudFront-named rows appeared as zero-cost EC2 transfer categories. Databricks Free Edition is outside this AWS total. [Usage and service breakdown](../evidence/week-02/day-05/weekend-operations/02-cost-explorer.json)

## Monthly scenarios and cost while stopped

The model uses unit rates derived from reported charges and usage, with public rates for reference. It assumes storage is held for a full month and excludes transfer, requests, taxes, credits and future monitoring costs.

| Component | Model |
| --- | --- |
| Linux compute and dynamic IPv4 | `$0.0376 + $0.005` per running hour. Twelve configured December workdays at 16.25 hours each total 195 hours and **$8.31**. This excludes runtime outside those windows. |
| EBS | One encrypted 30 GiB gp3 volume at baseline 3,000 IOPS and 125 MiB/s, about **$2.40 per full month**, including stopped time. |
| Private ECR | Approximately 1.91 GB of summed image metadata at `$0.10/GB-month` gives a **$0.19/month** planning proxy. Shared layers and storage history affect billed usage. |
| S3 | Storage for 1,316,183 bytes is below **$0.01/month** at the current footprint. Retained versions and requests still count. |
| **Storage while stopped** | **About $2.59 per full month** at the current footprint, plus storage-related requests. EC2 compute stops charging when stopped and the auto-assigned IPv4 is released. |
| **Scenario totals** | **$10.90** for the 12 scheduled December windows plus a full month of retained storage. **$16.44** for a 20-workday month at the same operating window. |

The 195-hour schedule scenario is **$0.90 above** the $10 allocation before the excluded charges and any runtime outside the configured windows. Review the operating window or allocation with BJIT before changing schedules. [Live calendar](../evidence/660741/03-scheduler-and-power-history.json) · [Earlier estimate](660719-aws-foundation.md#cost-and-operating-limits) · [EC2 stop/start](https://docs.aws.amazon.com/ec2/latest/UserGuide/Stop_Start.html) · [EBS pricing](https://aws.amazon.com/ebs/pricing/) · [ECR pricing](https://aws.amazon.com/ecr/pricing/) · [S3 pricing](https://aws.amazon.com/s3/pricing/) · [VPC pricing](https://aws.amazon.com/vpc/pricing/)

## Cost controls in place

- One standard-credit `t3a.medium`, one baseline gp3 disk and no NAT gateway, Elastic IP or AWS load balancer in the reviewed scope.
- Date-bounded EC2 schedules exclude Saturdays, Sundays and project holidays. Victory Day has an enabled midnight stop and no project start. [Victory Day evidence](../evidence/660741/README.md)
- Private ECR repositories have Terraform lifecycle rules for untagged images. Keep raw data and backups in their existing private buckets. Review state versions and backup retention before any lifecycle change. [ECR IaC](../infra/terraform/aws/prod/ecr.tf) · [Backup retention proposal](backup-recovery.md#recovery-and-retention)
- SSM avoids an extra bastion. Databricks Free Edition is outside the AWS total. The assigned job currently has a validator and a Bronze/Silver processing task. The exporter retains a checkpoint and reuses staged bytes during retries. [Databricks readback](../evidence/660741/05-databricks.json)

Continue twice-weekly scoped Cost Explorer reviews. Missing seven-day log retention and the untagged AWS-generated default security group, main route table and network ACL remain follow-ups. Ask the billing administrator for a trainee-scoped reconciliation or screenshot if tag coverage needs verification. [Screenshot guide](../evidence/week-02/day-05/weekend-operations/commands-and-screenshots.md)

## December 17 PROD host alarms

The new CPU and memory alarms each evaluate one standard-resolution metric. The published rate gives an incremental estimate of **$0.20 per month** for both alarms before eligible allowances and SNS usage. They reuse the existing metrics and a single SNS email subscription. This estimate is separate from the older billed snapshot and operating-window scenarios above. [Alarm evidence](../evidence/660744/prod-host-alarms/README.md) · [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/) · [SNS pricing](https://aws.amazon.com/sns/pricing/)
