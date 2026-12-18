# LibraFlow PROD host alarms

The PROD Terraform stack uses the existing five-minute metrics for the assigned EC2 instance in `us-east-2`. Each alarm enters ALARM when one five-minute **Average** reaches **80% or above**.

| Alarm | Namespace and metric | Dimension |
| --- | --- | --- |
| `trainee-30260-libraflow-alarm-prod-high-cpu` | `AWS/EC2` · `CPUUtilization` | PROD `InstanceId` |
| `trainee-30260-libraflow-alarm-prod-high-memory` | `LibraFlow/Host` · `mem_used_percent` | PROD `InstanceId` |

The SNS topic resource is `trainee-30260-libraflow-sns-prod-alerts` and its display name is `libraflow-prod-alerts`. The instructor's AWS guideline requires the trainee prefix and ownership tags. The topic policy allows the CloudWatch service to publish from the two enumerated alarm ARNs in the assigned account. Both alarms send ALARM and OK notifications to the same email subscription. [AWS alarm notifications](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Notify_Users_Alarm_Changes.html) · [SNS subscription confirmation](https://docs.aws.amazon.com/sns/latest/dg/sns-email-notifications.html)

When utilization telemetry stops, `treat_missing_data = "missing"` lets the alarm enter INSUFFICIENT_DATA. There are no actions for that state, so a scheduled EC2 shutdown by itself does not generate an alarm or an OK message. New measurements can produce an OK notification when the node starts and the status changes to OK. [CloudWatch missing data](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/alarms-and-missing-data.html)

## Apply and test

Set `prod_alert_email` in the ignored local `terraform.tfvars` of the existing PROD stack. The SNS subscription requests a one-time confirmation from the recipient mailbox. Keep the enabled setting with the other active PROD inputs for later plans.

```powershell
$env:AWS_PROFILE = 'libraflow'
$root = 'infra/terraform/aws/prod'
terraform "-chdir=$root" plan -input=false '-var-file=office-access.tfvars' '-var-file=schedule.tfvars' '-target=aws_sns_topic.prod_alerts' '-target=aws_sns_topic_subscription.prod_alert_email' '-target=aws_cloudwatch_metric_alarm.prod_host_high' '-out=host-alarms.tfplan'
terraform "-chdir=$root" show host-alarms.tfplan
```

Review the saved plan before applying. The first plan should contain the two metric alarms, topic and subscription. In the running stack, verify both alarms are OK, have recent low metric samples and have the one SNS topic as their only ALARM and OK action. Confirm the subscriber in SNS before initiating a test.

```powershell
aws --profile libraflow --region us-east-2 cloudwatch set-alarm-state --alarm-name trainee-30260-libraflow-alarm-prod-high-cpu --state-value ALARM --state-reason "Controlled LibraFlow SNS delivery test. No workload change."
```

Run the corresponding test for the memory alarm and let the metric evaluator return both alarms to OK. Capture ALARM and OK emails and confirm the history recorded the transitions and delivery actions. Verify that both thresholds are still 80%, both periods are 300 seconds and a repeat Terraform plan shows no changes. [SetAlarmState behavior](https://docs.aws.amazon.com/cli/latest/reference/cloudwatch/set-alarm-state.html)

## Cost and evidence

Two standard single-metric alarms add about **$0.20 per month** at the published rate before eligible allowances. The alarms reuse the basic EC2 CPU metric and existing five-minute memory metric. One subscriber and few expected state transitions keep SNS request and email costs minimal. [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/) · [SNS pricing](https://aws.amazon.com/sns/pricing/)

[Terraform alarm definitions](../infra/terraform/aws/prod/host-alarms.tf) · [Task #660744 evidence](../evidence/660744/git-sync.md)
