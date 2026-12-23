# ADR 0027 | Independent PROD readiness and office-hours acceptance

**Version 1.0 | 23 December 2026 | Implemented**

**Context.** A local laptop and tunnel cannot establish continuous host sampling.

**Options considered.** Keep the private gateway as the only observer or run the independent collector already described in the Dec 21 record. The 07:45 to midnight export and the separate office-hours export both exist.

**Decision.** Use EC2 and CloudWatch for independent sampling and SNS for paging. The instructor confirmed 08:00 to 17:00 Dhaka for the Dec 22 SLO. Retain the longer result as supplementary evidence.

**Reasons.** The node can continue publishing during workstation outages. A separate heartbeat distinguishes publication gaps.

**Consequences.** [Office results](../06-runbook.md#office-hours-slo) passed. Paging remains 07:50 to midnight on configured days. After the power change, the historical five-minute startup allowance no longer follows the actual boot. The historical estimate below uses the original assumptions. Follow the [updated cost model](../08-cost-report.md).

## Dec 21 design record

**Date** 2026-12-21 · **Tracking** #660737, #660744, #660747

PROD readiness previously relied on a running workstation and its SSM tunnel. The existing EC2 and CloudWatch Agent metrics covered CPU and RAM. Checkpoint 3 also requires application readiness while the workstation is offline and evidence from a controlled service failure.

Run the minute collector on the existing node and evaluate its metrics in CloudWatch. Reuse the loopback gateway and the current instance profile grant for `LibraFlow/Host`. Use the AWS-managed EC2 status stream to detect an inaccessible instance and separate the collector heartbeat from service failure. Derive the alert calendar from enabled start and stop pairs in Terraform. Send ALARM and OK transitions to the confirmed SNS topic. Restrict the topic publisher to the exact alarm ARNs.

The collector keeps workload and ingress checks close to the application. A host outage is visible through AWS even when the collector cannot publish. A gateway or collector outage can be distinguished from an EC2 outage. The minute-level availability denominator is the whole verified operating window. Past gaps remain visible. The alarm window includes a five-minute startup allowance and requires three breaches in five periods to tolerate delayed telemetry.

The deployment adds fifteen standard-resolution alarms and seventeen custom metric series, with an estimated gross recurring cost of **USD 6.60 per month** for those two items. At roughly one batch per minute over about 21 working days, add about USD 0.20 for requests if outside the applicable CloudWatch free tier. Account-level allowances and delivery usage determine the actual bill. [AWS CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/)
