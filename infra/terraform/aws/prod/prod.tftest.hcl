mock_provider "aws" {
  override_during = plan

  mock_resource "aws_instance" {
    defaults = {
      id  = "i-0123456789abcdef0"
      arn = "arn:aws:ec2:us-east-2:123456789012:instance/i-0123456789abcdef0"
    }
  }
}

variables {
  aws_account_id           = "123456789012"
  permissions_boundary_arn = "arn:aws:iam::123456789012:policy/BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY"
  vpc_cidr                 = "10.60.0.0/16"
  public_subnet_cidr       = "10.60.1.0/24"
  prod_ami_id              = "ami-0123456789abcdef0"
  prod_operating_schedule  = null
}

run "prod_node" {
  command = plan

  assert {
    condition = (
      aws_instance.app.instance_type == "t3a.medium" && aws_instance.app.root_block_device[0].encrypted &&
      aws_instance.app.root_block_device[0].volume_size == 30 && aws_instance.app.root_block_device[0].volume_type == "gp3" &&
      aws_instance.app.metadata_options[0].http_tokens == "required" &&
      aws_instance.app.metadata_options[0].http_put_response_hop_limit == 1
    )
    error_message = "EC2 size, encrypted storage or IMDSv2 changed."
  }

  assert {
    condition = (
      length(aws_security_group.app.ingress) == 0 &&
      alltrue([for rule in aws_security_group.app.egress : rule.from_port == 443 && rule.to_port == 443]) &&
      length(aws_scheduler_schedule.prod) == 0 && length(aws_iam_role.prod_scheduler) == 0
    )
    error_message = "The compute-only plan must have no ingress or schedule resources."
  }

  assert {
    condition = (
      aws_instance.app.volume_tags.Owner == "trainee-30260" &&
      aws_instance.app.tags.Name == "trainee-30260-libraflow-ec2-app-01" &&
      strcontains(aws_instance.app.user_data, "libraflow-local-retain")
    )
    error_message = "The node or storage metadata changed."
  }
}

run "disabled_schedule" {
  command = plan

  variables {
    prod_operating_schedule = {
      dates = [
        "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15", "2026-12-17", "2026-12-18",
        "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29",
      ]
      initial_stop_date = "2026-12-10"
    }
  }

  assert {
    condition = length(aws_scheduler_schedule.prod) == 25 && alltrue([
      for entry in aws_scheduler_schedule.prod :
      entry.state == "DISABLED" && entry.group_name == "default" && entry.schedule_expression_timezone == "Asia/Dhaka" &&
      entry.flexible_time_window[0].mode == "OFF" && entry.action_after_completion == "NONE" &&
      one(jsondecode(entry.target[0].input).InstanceIds) == aws_instance.app.id
    ])
    error_message = "Expected 25 disabled, one-time default-group schedules for the Terraform-managed instance."
  }

  assert {
    condition = alltrue([
      for date in var.prod_operating_schedule.dates :
      aws_scheduler_schedule.prod["start-${replace(date, "-", "")}"].schedule_expression == (
        contains(["2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29"], date) ? "at(${date}T09:00:00)" : "at(${date}T07:45:00)"
      ) &&
      aws_scheduler_schedule.prod["stop-${formatdate("YYYYMMDD", timeadd("${date}T00:00:00Z", "24h"))}"].schedule_expression ==
      (contains(["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29"], date) ?
        "at(${date}T18:30:00)" : "at(${formatdate("YYYY-MM-DD", timeadd("${date}T00:00:00Z", "24h"))}T00:00:00)"
      )
    ]) && aws_scheduler_schedule.prod["stop-20261210"].schedule_expression == "at(2026-12-10T00:00:00)"
    error_message = "Keep elapsed events unchanged, stop at 18:30 from December 22 and start at 09:00 from December 23."
  }

  assert {
    condition = alltrue([
      for key, entry in aws_scheduler_schedule.prod : startswith(key, "start-") ? (
        entry.target[0].arn == "arn:aws:scheduler:::aws-sdk:ec2:startInstances" &&
        entry.target[0].retry_policy[0].maximum_retry_attempts == 0 &&
        entry.target[0].retry_policy[0].maximum_event_age_in_seconds == 60
        ) : (
        entry.target[0].arn == "arn:aws:scheduler:::aws-sdk:ec2:stopInstances" &&
        entry.target[0].retry_policy[0].maximum_retry_attempts == 3 &&
        entry.target[0].retry_policy[0].maximum_event_age_in_seconds == 300
      )
    ])
    error_message = "Start retries must be disabled, and each operation must use its exact EC2 API target."
  }

  assert {
    condition = (
      aws_iam_role.prod_scheduler[0].permissions_boundary == var.permissions_boundary_arn &&
      jsondecode(aws_iam_role.prod_scheduler[0].assume_role_policy).Statement[0].Principal.Service == "scheduler.amazonaws.com" &&
      jsondecode(aws_iam_role.prod_scheduler[0].assume_role_policy).Statement[0].Condition.StringEquals["aws:SourceAccount"] == var.aws_account_id &&
      jsondecode(aws_iam_role.prod_scheduler[0].assume_role_policy).Statement[0].Condition.ArnEquals["aws:SourceArn"] ==
      "arn:aws:scheduler:us-east-2:${var.aws_account_id}:schedule-group/default" &&
      toset(jsondecode(aws_iam_role_policy.prod_scheduler[0].policy).Statement[0].Action) == toset(["ec2:StartInstances", "ec2:StopInstances"]) &&
      one(jsondecode(aws_iam_role_policy.prod_scheduler[0].policy).Statement).Resource == aws_instance.app.arn
    )
    error_message = "The execution role must retain its boundary, default-group trust, and exact instance permissions."
  }
}

run "holiday_rejected" {
  command = plan
  variables {
    prod_operating_schedule = { dates = ["2026-12-16"] }
  }
  expect_failures = [var.prod_operating_schedule]
}

run "selected_schedules_enabled" {
  command = plan

  variables {
    prod_operating_schedule = {
      dates             = ["2026-12-10", "2026-12-11"]
      initial_stop_date = "2026-12-10"
    }
    prod_enabled_schedule_keys = ["stop-20261210", "start-20261210"]
  }

  assert {
    condition = toset([
      for key, entry in aws_scheduler_schedule.prod : key if entry.state == "ENABLED"
    ]) == toset(["stop-20261210", "start-20261210"])
    error_message = "Only the selected midnight stop and morning start should be enabled."
  }
}

run "unplanned_activation_rejected" {
  command = plan

  variables {
    prod_operating_schedule    = { dates = ["2026-12-10"] }
    prod_enabled_schedule_keys = ["start-20261212"]
  }

  expect_failures = [var.prod_enabled_schedule_keys]
}

run "second_holiday_rejected" {
  command = plan
  variables {
    prod_operating_schedule = { dates = ["2026-12-25"] }
  }
  expect_failures = [var.prod_operating_schedule]
}

run "saturday_rejected" {
  command = plan
  variables {
    prod_operating_schedule = { dates = ["2026-12-12"] }
  }
  expect_failures = [var.prod_operating_schedule]
}

run "sunday_rejected" {
  command = plan
  variables {
    prod_operating_schedule = { dates = ["2026-12-13"] }
  }
  expect_failures = [var.prod_operating_schedule]
}

run "unapproved_times_rejected" {
  command = plan
  variables {
    prod_operating_schedule = { dates = ["2026-12-10"], start_time = "09:00", stop_time = "18:00" }
  }
  expect_failures = [var.prod_operating_schedule]
}

run "handover_start_rejected" {
  command = plan
  variables {
    prod_operating_schedule = { dates = ["2026-12-30"] }
  }
  expect_failures = [var.prod_operating_schedule]
}

run "late_initial_stop_rejected" {
  command = plan
  variables {
    prod_operating_schedule = { dates = ["2026-12-10"], initial_stop_date = "2026-12-11" }
  }
  expect_failures = [var.prod_operating_schedule]
}

run "handover_observability_and_backup" {
  command = plan

  variables {
    prod_operating_schedule = {
      dates   = ["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29"]
      enabled = true
    }
    monitoring_enabled           = true
    prod_alert_email             = "operator@example.invalid"
    prod_readiness_instance_id   = "i-0123456789abcdef0"
    enable_backup_bucket         = true
    enable_backup_host_s3_access = true
  }

  assert {
    condition = (
      length(aws_cloudwatch_metric_alarm.prod_readiness) == 15 &&
      length(aws_cloudwatch_metric_alarm.prod_host_high) == 2 &&
      length(aws_cloudwatch_log_group.monitoring) == 6 &&
      alltrue([for g in aws_cloudwatch_log_group.monitoring : g.retention_in_days == 7]) &&
      length(aws_iam_role_policy.app_backup) == 1 &&
      alltrue([for s in aws_scheduler_schedule.prod : s.state == "ENABLED"])
    )
    error_message = "Preserve both alarm sets, seven-day logs, scheduled backup policy and enabled calendar."
  }
}

run "backup_permission_requires_bucket" {
  command = plan
  variables {
    enable_backup_host_s3_access = true
  }
  expect_failures = [var.enable_backup_host_s3_access]
}
