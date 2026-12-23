# LibraFlow AWS cost report

**Version 1.0 | 22 December 2026 | Historical estimate**

> Use the [updated cost report](08-cost-report.md) for later postings, operating assumptions and cleanup. Presentation scheduling below is historical.

December 22, 2026 · #660758 · MH09 and MH10 · Ohio (`us-east-2`)

**The December 22 billing snapshot shows $6.39 against $10. The shorter calendar projects about $10.64 before the presentation.** Escalate the remaining budget risk to the lead. The December 22 start at 07:45 and 18:30 stop give 10.75 hours. Four later days at 09:00?18:30 add 38 hours. Compared with the original 81.25 hours, 32.5 fewer hours at $0.0426 save about $1.38 on compute and public IPv4. This adjusts the original rounded estimate only, holding storage and monitoring assumptions fixed. It is not a new billing measurement. [Revised schedule](../infra/terraform/aws/prod/schedule.tfvars.example)

Original sources include the [Billing extract](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/aws-cost-explorer.json) · [Calculations](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/cost-and-schedule-checks.json) · [Prior cost report and allocation](https://github.com/talhasifat/libraflow/blob/686ccce48a0ba0d47fceb5fdfb677d834d217a66/docs/cost-report.md)

## Reported charges

At 11:44 Dhaka on December 22, Cost Explorer returned **$6.3872227754** in estimated unblended costs for December 1–21 UTC. December 22 was partial and showed $0 posted. The total uses **63.87%** of the allocation and leaves **$3.61** against posted charges. The daily sum and service totals agreed. Filtering on `Owner=trainee-30260` and then adding `Project=libraflow` produced the same service totals. The request grouped by service and usage type across regions. Project resources were inventoried in Ohio. The API request used December 23 as the exclusive end date. [Cost Explorer query results](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/aws-cost-explorer.json) · [AWS cost query semantics](https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_GetCostAndUsage.html)

| Service | Reported USD | Observed usage |
|---|---:|---|
| EC2 compute | 4.76275026 | 126.668889 hours of Linux t3a.medium plus minor transfer |
| EC2 Other | 0.96777185 | 12.096774 GB-month of gp3 plus transfer |
| VPC | 0.63379585 | 126.759169 public IPv4 hours |
| ECR | 0.02112178 | 0.211218 GB-month |
| S3 | 0.00171438 | Storage, 273 Tier 1 and 830 Tier 2 requests |
| CloudWatch | 0.00006867 | Log storage. Ingestion showed 0.081709 GB with $0 attributed |
| SNS | 0.00000000 | 28 SMTP delivery attempts and 75 requests |

All daily rows were estimated. Late charges, untagged usage and account-level monitoring or API charges can change the total. The scoped AWS forecast returned `DataUnavailableException`. No AWS Budget name or filter matched LibraFlow or 30260. Treat $10 as the project allocation and review the same filters twice weekly and again after handover billing settles. [Budget and monitoring inventory](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/monitoring-and-budget.json)

## Original scenarios before the December 22 schedule change

| Scenario | Runtime | Estimated USD | Basis |
|---|---:|---:|---|
| December projection | 81.25 additional hours | **12.02** | Posted through December 21 plus five workdays and ten days of retained resources |
| Full original configuration over 12 workdays | 195 hours | **14.54** | All current resources in place for the full 31-day month |
| Typical 20-workday month | 325 hours | **21.21** | Same configuration and daily window |
| Stopped for a month | 0 hours | **4.54** | Retained storage and alarms at the current footprint |

December includes the full December 22 window because the cost baseline ends December 21 UTC. Other operating dates are December 23, 24, 28 and 29. Storage and alarms are conservatively retained through December 31. Even the posted amount plus the remaining compute, IPv4 and gp3 alone comes to about **$10.62**. Each additional presentation hour adds about **$0.043** for EC2 and IPv4 plus applicable monitoring and requests. A shorter approved operating window saves the same compute and IPv4 amount per hour. Any change must account for CP3, the exporter and the 23:45 backup. [Execution calendar](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/lifecycle-schedules.json) · [Component calculations](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/cost-and-schedule-checks.json)

### Calculation assumptions

- **Compute and network.** Each 07:45–00:00 Dhaka window lasts 16.25 hours. Billed cost divided by usage gives $0.0376 per compute hour and $0.005 per in-use public IPv4 hour. The single running instance passed both status checks. The assigned VPC had zero NAT gateways or load balancers. No attached or project-tagged Elastic IP was found. [Inventory](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/resource-inventory.json) · [IPv4 pricing](https://aws.amazon.com/vpc/pricing/)
- **Storage.** One encrypted 30 GiB gp3 disk at $0.08 per GB-month costs $2.40 per full month, including stopped time. No attached-volume or project-tagged snapshots or tagged unattached disks were found. ECR's 84 image records sum to 4.369 GB at $0.10 per GB-month, about $0.44. Shared layers make this an approximate planning figure. S3 holds 100 versions totaling 3,002,075 bytes, below $0.01 per month at $0.023 per GB-month. Storage estimates use decimal GB and the current footprint. [Storage readback](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/retention-verification.json) · [Billed usage and units](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/aws-cost-explorer.json) · [EC2 stop/start behavior](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Stop_Start.html)
- **Monitoring.** The footprint now includes 17 standard-resolution alarm metrics at $0.10 each per month and 19 recently active custom metric series at $0.30 each per month, before allowances. Model 17 hourly reporting intervals per working day over 744 hours. The December projection includes $0.55 for alarms and $0.65 for custom metrics after the cutoff. Six log groups received 87,734,863 bytes across four operating days in December 15–21 UTC. Apply $0.50 per GB to that daily average and $0.03 per GB-month to the observed 40,674,610 bytes of stored logs. Actual series activity, compression, retention and account allowances can change charges. [Ohio price list extract](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/ohio-monitoring-prices.json) · [Metric and alarm inventory](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/monitoring-and-budget.json) · [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/)
- **Other usage.** The tagged view shows $0 for SNS and no separate Scheduler or Systems Manager charges. The project has one confirmed SNS email subscription and nine standard parameters. The forward model excludes variable requests, transfers, query usage, additional notifications, taxes, credits and any costs outside the scoped AWS account data. Databricks Free Edition is outside this AWS calculation.

## Lifecycle decisions

All six log groups retain seven days. All five registries expire untagged images older than 14 days from push. All three buckets have versioning enabled and no lifecycle rule. The proposed 14-day backup retention still requires a decision. Preserve raw files, backup versions and Terraform state through review and record their authorized final disposition. [Control evidence](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/README.md) · [Backup retention proposal](backup-recovery.md#recovery-and-retention)

At the earlier inspection CloudTrail matched all 16 elapsed start and stop requests. Nine actions were then pending. The updated last stop is December 29 at 18:30 Dhaka. The December 30 presentation needs a manual start. Use the [current runbook](06-runbook.md) for the revised hours. [Presentation, shutdown and cleanup checklist](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/final-cleanup-checklist.md)
