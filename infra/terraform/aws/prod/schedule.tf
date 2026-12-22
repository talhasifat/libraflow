# Redmine #660724. Omitting this input keeps the compute plan free of scheduler resources.
variable "prod_operating_schedule" {
  description = "Asia/Dhaka working dates. The original hours apply through the morning of December 22, followed by 09:00–18:30."
  type = object({
    dates             = set(string)
    start_time        = optional(string, "07:45")
    stop_time         = optional(string, "00:00")
    initial_stop_date = optional(string)
    enabled           = optional(bool, false)
  })
  default = null

  validation {
    condition = var.prod_operating_schedule == null ? true : try(
      length(var.prod_operating_schedule.dates) > 0 && alltrue([
        for date in var.prod_operating_schedule.dates :
        can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}$", date)) &&
        contains(["Mon", "Tue", "Wed", "Thu", "Fri"], formatdate("EEE", "${date}T00:00:00Z")) &&
        !contains(["2026-12-16", "2026-12-25"], date) &&
        timecmp("${date}T00:00:00Z", "2026-12-01T00:00:00Z") >= 0 &&
        timecmp("${date}T00:00:00Z", "${local.schedule_handover_date}T00:00:00Z") < 0
      ]), false
    )
    error_message = "Provide working dates from December 1 through December 29, 2026, excluding weekends and December 16 and 25."
  }

  validation {
    condition = var.prod_operating_schedule == null ? true : (
      var.prod_operating_schedule.start_time == "07:45" && var.prod_operating_schedule.stop_time == "00:00"
    )
    error_message = "Keep the historical 07:45 starts and following-day 00:00 stops for events before the cutover."
  }

  validation {
    condition = try(var.prod_operating_schedule.initial_stop_date, null) == null ? true : try(
      can(regex("^2026-12-[0-9]{2}$", var.prod_operating_schedule.initial_stop_date)) &&
      timecmp(
        "${var.prod_operating_schedule.initial_stop_date}T00:00:00Z",
        "${sort(tolist(var.prod_operating_schedule.dates))[0]}T00:00:00Z"
      ) <= 0, false
    )
    error_message = "The optional initial stop must be a December 2026 date on or before the first scheduled startup."
  }

}

variable "prod_enabled_schedule_keys" {
  description = "Individual schedule keys to enable when the full calendar remains disabled."
  type        = set(string)
  default     = []

  validation {
    condition     = length(setsubtract(var.prod_enabled_schedule_keys, keys(local.schedule_invocations))) == 0
    error_message = "Each enabled schedule key must match a start or stop in the supplied calendar."
  }
}

locals {
  schedule_handover_date = "2026-12-30"
  schedule_group_name    = "default"
  schedule_group_arn     = "arn:aws:scheduler:${local.aws_region}:${var.aws_account_id}:schedule-group/${local.schedule_group_name}"
  operating_dates        = var.prod_operating_schedule == null ? toset([]) : var.prod_operating_schedule.dates
  initial_stop_date      = try(var.prod_operating_schedule.initial_stop_date, null)
  # The December 22 startup already ran. Keep the original next-midnight
  # resource keys so each future stop is updated in place, without duplicates.
  hours_cutover = "2026-12-22T00:00:00Z"
  stop_times = merge(
    local.initial_stop_date == null ? {} : { (local.initial_stop_date) = "${local.initial_stop_date}T00:00:00" },
    {
      for date in local.operating_dates :
      formatdate("YYYY-MM-DD", timeadd("${date}T00:00:00Z", "24h")) => (
        timecmp("${date}T00:00:00Z", local.hours_cutover) >= 0 ?
        "${date}T18:30:00" :
        "${formatdate("YYYY-MM-DD", timeadd("${date}T00:00:00Z", "24h"))}T${var.prod_operating_schedule.stop_time}:00"
      )
    }
  )
  schedule_invocations = merge(
    {
      for date in local.operating_dates : "start-${replace(date, "-", "")}" => {
        action          = "startInstances"
        when            = timecmp("${date}T00:00:00Z", local.hours_cutover) > 0 ? "${date}T09:00:00" : "${date}T${var.prod_operating_schedule.start_time}:00"
        retries         = 0
        max_age_seconds = 60
      }
    },
    {
      for date, stop_time in local.stop_times : "stop-${replace(date, "-", "")}" => {
        action          = "stopInstances"
        when            = stop_time
        retries         = 3
        max_age_seconds = 300
      }
    }
  )
}

resource "aws_iam_role" "prod_scheduler" {
  count                = var.prod_operating_schedule == null ? 0 : 1
  name                 = "${local.name_prefix}-role-scheduler"
  permissions_boundary = data.aws_iam_policy.boundary.arn

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "scheduler.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = {
        StringEquals = { "aws:SourceAccount" = var.aws_account_id }
        ArnEquals    = { "aws:SourceArn" = local.schedule_group_arn }
      }
    }]
  })

  tags = {
    Name = "${local.name_prefix}-role-scheduler"
  }
}

resource "aws_iam_role_policy" "prod_scheduler" {
  count = length(aws_iam_role.prod_scheduler)
  name  = "${local.name_prefix}-policy-ec2-schedule"
  role  = aws_iam_role.prod_scheduler[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ec2:StartInstances", "ec2:StopInstances"]
      Resource = aws_instance.app.arn
    }]
  })
}

resource "aws_scheduler_schedule" "prod" {
  for_each = local.schedule_invocations

  name                         = "${local.name_prefix}-schedule-${each.key}"
  group_name                   = local.schedule_group_name
  schedule_expression          = "at(${each.value.when})"
  schedule_expression_timezone = "Asia/Dhaka"
  action_after_completion      = "NONE"
  state                        = var.prod_operating_schedule.enabled || contains(var.prod_enabled_schedule_keys, each.key) ? "ENABLED" : "DISABLED"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = "arn:aws:scheduler:::aws-sdk:ec2:${each.value.action}"
    role_arn = aws_iam_role.prod_scheduler[0].arn
    input    = jsonencode({ InstanceIds = [aws_instance.app.id] })

    retry_policy {
      maximum_event_age_in_seconds = each.value.max_age_seconds
      maximum_retry_attempts       = each.value.retries
    }
  }

  depends_on = [aws_iam_role_policy.prod_scheduler]
}
