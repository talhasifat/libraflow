variable "monitoring_enabled" {
  description = "Create LibraFlow CloudWatch monitoring resources after BJIT authorization"
  type        = bool
  default     = false
}

locals {
  monitoring_log_components = setunion(local.application_components, toset(["host"]))
  monitoring_log_prefix     = "/${local.project_tags.Owner}/libraflow/prod"
}

resource "aws_cloudwatch_log_group" "monitoring" {
  for_each          = var.monitoring_enabled ? local.monitoring_log_components : toset([])
  name              = "${local.monitoring_log_prefix}/${each.key}"
  retention_in_days = 7
  tags              = { Name = "${local.name_prefix}-log-prod-${each.key}" }
}

resource "aws_iam_role_policy" "monitoring" {
  count = var.monitoring_enabled ? 1 : 0
  name  = "${local.name_prefix}-policy-monitoring"
  role  = aws_iam_role.app.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "PublishLibraFlowHostMetrics"
        Effect   = "Allow"
        Action   = ["cloudwatch:PutMetricData"]
        Resource = "*"
        Condition = {
          StringEquals = {
            "aws:RequestedRegion"  = local.aws_region
            "cloudwatch:namespace" = "LibraFlow/Host"
          }
        }
      },
      {
        Sid       = "WriteOnlyAssignedLogStreams"
        Effect    = "Allow"
        Action    = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
        Resource  = [for group in aws_cloudwatch_log_group.monitoring : "${group.arn}:*"]
        Condition = { StringEquals = { "aws:RequestedRegion" = local.aws_region } }
      }
    ]
  })
}
