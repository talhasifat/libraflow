variable "prod_readiness_instance_id" {
  description = "Existing assigned PROD node to monitor. Null leaves independent readiness alarms disabled."
  type        = string
  default     = null

  validation {
    condition     = var.prod_readiness_instance_id == null ? true : can(regex("^i-[0-9a-f]{17}$", var.prod_readiness_instance_id))
    error_message = "Provide the assigned EC2 instance ID."
  }
}

data "aws_instance" "readiness_node" {
  count       = var.prod_readiness_instance_id == null ? 0 : 1
  instance_id = var.prod_readiness_instance_id
  instance_tags = merge(local.project_tags, {
    Name = "${local.name_prefix}-ec2-app-01"
  })
}

locals {
  readiness_enabled_schedule = {
    for key, invocation in local.schedule_invocations : key => invocation
    if try(var.prod_operating_schedule.enabled, false) || contains(var.prod_enabled_schedule_keys, key)
  }
  readiness_dates = sort([
    for invocation in local.readiness_enabled_schedule : substr(invocation.when, 0, 10)
    if invocation.action == "startInstances"
  ])
  readiness_has_paired_stops = alltrue([
    for date in local.readiness_dates : contains(keys(local.readiness_enabled_schedule),
    "stop-${formatdate("YYYYMMDD", timeadd("${date}T00:00:00Z", "24h"))}")
  ])

  # The power calendar supports December 2026 only. In UTC a Dhaka workday is
  # 01:45 through 18:00 on the same date. Permit five minutes for scheduled boot
  # before paging, while SLI reporting includes the entire scheduled window.
  readiness_day_filter = length(local.readiness_dates) == 0 ? "0" : join(" OR ", [
    for date in local.readiness_dates : "DATE(clock) == ${tonumber(substr(date, 8, 2))}"
  ])
  readiness_window = "(YEAR(clock) == 2026 AND MONTH(clock) == 12 AND (${local.readiness_day_filter}) AND (HOUR(clock) * 60 + MINUTE(clock)) >= 110 AND HOUR(clock) < 18)"

  readiness_ec2_metrics = {
    ec2-system   = { metric = "StatusCheckFailed_System", expression = "FILL(raw, 0)", description = "EC2 system status check failed" }
    ec2-instance = { metric = "StatusCheckFailed_Instance", expression = "FILL(raw, 0)", description = "EC2 instance status check failed" }
    ec2-unavailable = {
      metric      = "StatusCheckFailed"
      expression  = "FILL(raw, 1)"
      description = "EC2 combined status check failed or the AWS-managed metric stopped arriving"
    }
  }
  readiness_collector_metrics = merge(
    { for service in local.application_components : "readiness-${service}" => {
      metric = "ReadinessSuccess", dimensions = { Service = service }, expression = "1 - FILL(raw, 1)", description = "${service} readiness request failed its HTTP or response validation"
    } },
    { for store in ["postgres", "mongodb", "rabbitmq"] : "readiness-${store}" => {
      metric = "StoreReady", dimensions = { Component = store }, expression = "1 - FILL(raw, 1)", description = "${store} Kubernetes readiness check failed"
    } },
    {
      k3s-api = {
        metric = "K3sReady", dimensions = {}, expression = "1 - FILL(raw, 1)", description = "K3s API readiness or namespace workload read failed"
      }
      workload-replicas = {
        metric = "WorkloadsReady", dimensions = {}, expression = "1 - FILL(raw, 1)", description = "One or more required PROD workloads lack available replicas"
      }
      ingress-http = {
        metric = "IngressHealthy", dimensions = {}, expression = "1 - FILL(raw, 1)", description = "The node-local PROD ingress failed to return the LibraFlow application over HTTP"
      }
      collector-heartbeat = {
        metric = "ReadinessHeartbeat", dimensions = {}, expression = "1 - FILL(raw, 0)", description = "The PROD readiness collector did not publish a complete round"
      }
    }
  )
  prod_readiness_metrics = {
    for key, alarm in merge(
      { for key, alarm in local.readiness_ec2_metrics : key => merge(alarm, { namespace = "AWS/EC2", statistic = "Maximum", dimensions = {} }) },
      { for key, alarm in local.readiness_collector_metrics : key => merge(alarm, { namespace = "LibraFlow/Host", statistic = "Minimum" }) },
    ) : key => alarm if var.prod_readiness_instance_id != null
  }
  prod_readiness_alarm_names = {
    for key in keys(local.prod_readiness_metrics) : key => "${local.name_prefix}-alarm-prod-${key}"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_readiness" {
  for_each = local.prod_readiness_metrics

  alarm_name          = local.prod_readiness_alarm_names[each.key]
  alarm_description   = "${each.value.description}. Expected hours follow the enabled Asia/Dhaka power calendar; startup paging begins at 07:50. At a planned close, OK can indicate the end of the alerting window."
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 5
  datapoints_to_alarm = 3
  threshold           = 1
  treat_missing_data  = "breaching"
  alarm_actions       = aws_sns_topic.prod_alerts[*].arn
  ok_actions          = aws_sns_topic.prod_alerts[*].arn
  tags                = { Name = local.prod_readiness_alarm_names[each.key] }

  metric_query {
    id          = "raw"
    return_data = false
    metric {
      metric_name = each.value.metric
      namespace   = each.value.namespace
      period      = 60
      stat        = each.value.statistic
      dimensions  = merge(each.value.dimensions, { InstanceId = data.aws_instance.readiness_node[0].id })
    }
  }

  metric_query {
    id          = "clock"
    expression  = "TIME_SERIES(1)"
    period      = 60
    return_data = false
  }

  metric_query {
    id          = "failure"
    expression  = "IF(${local.readiness_window}, ${each.value.expression}, 0)"
    period      = 60
    return_data = true
  }

  lifecycle {
    precondition {
      condition     = var.prod_alert_email != null && var.monitoring_enabled && length(local.readiness_dates) > 0 && local.readiness_has_paired_stops
      error_message = "Enable the existing SNS topic and host publisher, and provide enabled PROD start/stop pairs before enabling readiness alarms."
    }
  }
}
