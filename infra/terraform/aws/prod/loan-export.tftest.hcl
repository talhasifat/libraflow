mock_provider "aws" {
  override_during = plan

  mock_resource "aws_instance" {
    defaults = { arn = "arn:aws:ec2:us-east-2:072262450408:instance/i-0f1a37f32f9de0575" }
  }
}

variables {
  aws_account_id           = "072262450408"
  permissions_boundary_arn = "arn:aws:iam::072262450408:policy/BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY"
  vpc_cidr                 = "10.60.0.0/16"
  public_subnet_cidr       = "10.60.1.0/24"
}

run "loan_export_off_by_default" {
  command = plan

  assert {
    condition = (
      length(aws_iam_role.loan_export) == 0 && length(aws_iam_role_policy.loan_export) == 0 &&
      length(aws_iam_role_policy.loan_export_host) == 0
    )
    error_message = "The PROD plan must not create exporter IAM without explicit enablement."
  }
}

run "scoped_loan_export_role" {
  command = plan

  variables {
    enable_loan_export_iam = true
  }

  override_resource {
    target          = aws_iam_role.app
    values          = { arn = "arn:aws:iam::072262450408:role/trainee-30260-libraflow-role-app" }
    override_during = plan
  }

  override_resource {
    target          = aws_iam_role.loan_export[0]
    values          = { arn = "arn:aws:iam::072262450408:role/trainee-30260-libraflow-role-loan-export" }
    override_during = plan
  }

  assert {
    condition = (
      aws_iam_role.loan_export[0].permissions_boundary == var.permissions_boundary_arn &&
      aws_iam_role.loan_export[0].tags.Name == "trainee-30260-libraflow-role-loan-export" &&
      jsondecode(aws_iam_role.loan_export[0].assume_role_policy).Statement[0].Action == "sts:AssumeRole" &&
      jsondecode(aws_iam_role.loan_export[0].assume_role_policy).Statement[0].Principal.AWS == aws_iam_role.app.arn &&
      jsondecode(aws_iam_role.loan_export[0].assume_role_policy).Statement[0].Condition.ArnEquals["ec2:SourceInstanceArn"] == aws_instance.app.arn &&
      jsondecode(aws_iam_role.loan_export[0].assume_role_policy).Statement[0].Condition.NumericGreaterThanEquals["ec2:RoleDelivery"] == "2.0" &&
      jsondecode(aws_iam_role_policy.loan_export_host[0].policy).Statement[0].Condition ==
      jsondecode(aws_iam_role.loan_export[0].assume_role_policy).Statement[0].Condition &&
      jsondecode(aws_iam_role_policy.loan_export_host[0].policy).Statement[0].Resource == aws_iam_role.loan_export[0].arn &&
      jsondecode(aws_iam_role_policy.loan_export_host[0].policy).Statement[0].Action == "sts:AssumeRole" &&
      aws_iam_role_policy.loan_export_host[0].role == aws_iam_role.app.name &&
      aws_instance.app.metadata_options[0].http_tokens == "required" &&
      aws_instance.app.metadata_options[0].http_put_response_hop_limit == 1
    )
    error_message = "Only the existing node's IMDSv2 credentials may assume the scoped exporter role."
  }

  assert {
    condition = (
      toset([for item in jsondecode(aws_iam_role_policy.loan_export[0].policy).Statement : item.Action]) == toset(["s3:PutObject", "s3:GetObject", "ssm:GetParameter"]) &&
      alltrue([for item in jsondecode(aws_iam_role_policy.loan_export[0].policy).Statement :
        item.Action == "ssm:GetParameter" ? item.Resource == "arn:aws:ssm:us-east-2:072262450408:parameter/trainee-30260/libraflow/databricks-token" :
        item.Resource == "arn:aws:s3:::trainee-30260-libraflow-s3-data-raw/loans/date=*/loans-daily.jsonl"
      ]) && jsondecode(aws_iam_role_policy.loan_export[0].policy).Statement[0].Condition.StringEquals["s3:if-none-match"] == "*"
    )
    error_message = "The role must grant only conditional raw writes, scoped checksum reads and the exact token read."
  }
}
