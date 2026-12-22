variable "prod_alert_email" {
  description = "Confirmed owner email destination for PROD host alarms. Null disables SNS host alerting."
  type        = string
  default     = null

  validation {
    condition     = var.prod_alert_email == null ? true : can(regex("^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$", var.prod_alert_email))
    error_message = "Set prod_alert_email to one valid email address, or null to disable host alerting."
  }
}

locals {
  prod_alert_topic_name = "${local.name_prefix}-sns-prod-alerts"
  prod_alert_topic_arn  = "arn:aws:sns:${local.aws_region}:${var.aws_account_id}:${local.prod_alert_topic_name}"
  prod_host_alarm_metrics = {
    cpu    = { namespace = "AWS/EC2", metric = "CPUUtilization" }
    memory = { namespace = "LibraFlow/Host", metric = "mem_used_percent" }
  }
  prod_host_alarm_names = {
    for key in keys(local.prod_host_alarm_metrics) : key => "${local.name_prefix}-alarm-prod-high-${key}"
  }
}

resource "aws_sns_topic" "prod_alerts" {
  count = var.prod_alert_email == null ? 0 : 1

  name         = local.prod_alert_topic_name
  display_name = "libraflow-prod-alerts"
  tags         = { Name = local.prod_alert_topic_name }

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowTopicAdministrationByOwnerAccount"
        Effect    = "Allow"
        Principal = { AWS = "arn:aws:iam::${var.aws_account_id}:root" }
        Action = [
          "sns:GetTopicAttributes",
          "sns:SetTopicAttributes",
          "sns:ListSubscriptionsByTopic",
          "sns:Subscribe",
          "sns:DeleteTopic",
          "sns:ListTagsForResource",
          "sns:TagResource",
          "sns:UntagResource",
        ]
        Resource = local.prod_alert_topic_arn
      },
      {
        Sid       = "AllowOnlyLibraFlowProdAlarmsToPublish"
        Effect    = "Allow"
        Principal = { Service = "cloudwatch.amazonaws.com" }
        Action    = "sns:Publish"
        Resource  = local.prod_alert_topic_arn
        Condition = {
          StringEquals = { "aws:SourceAccount" = var.aws_account_id }
          ArnEquals = {
            "aws:SourceArn" = [
              for name in concat(values(local.prod_host_alarm_names), values(local.prod_readiness_alarm_names)) :
              "arn:aws:cloudwatch:${local.aws_region}:${var.aws_account_id}:alarm:${name}"
            ]
          }
        }
      },
    ]
  })
}

resource "aws_sns_topic_subscription" "prod_alert_email" {
  count     = var.prod_alert_email == null ? 0 : 1
  topic_arn = aws_sns_topic.prod_alerts[0].arn
  protocol  = "email"
  endpoint  = var.prod_alert_email
}

resource "aws_cloudwatch_metric_alarm" "prod_host_high" {
  for_each = var.prod_alert_email == null ? {} : local.prod_host_alarm_metrics

  alarm_name          = local.prod_host_alarm_names[each.key]
  alarm_description   = "Notify when the assigned LibraFlow PROD host's average ${each.key} usage reaches 80 percent in a five-minute period."
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 80
  evaluation_periods  = 1
  datapoints_to_alarm = 1
  period              = 300
  statistic           = "Average"
  unit                = "Percent"
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  dimensions          = { InstanceId = aws_instance.app.id }

  # A scheduled stop leaves these utilization metrics without samples.
  treat_missing_data        = "missing"
  insufficient_data_actions = []
  actions_enabled           = true
  alarm_actions             = [aws_sns_topic.prod_alerts[0].arn]
  ok_actions                = [aws_sns_topic.prod_alerts[0].arn]

  tags = { Name = local.prod_host_alarm_names[each.key] }
}
