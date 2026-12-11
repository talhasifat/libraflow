variable "enable_loan_export_iam" {
  description = "Allow the existing PROD host to assume the dedicated loan exporter role. Enable after reviewing the host credential broker and its Kubernetes isolation."
  type        = bool
  default     = false
}

locals {
  loan_export_role_name   = "${local.name_prefix}-role-loan-export"
  loan_export_raw_objects = "arn:aws:s3:::${local.name_prefix}-s3-data-raw/loans/date=*/loans-daily.jsonl"
  loan_export_token_path  = "parameter/${local.project_tags.Owner}/${local.project_tags.Project}/databricks-token"
  loan_export_host_conditions = {
    ArnEquals                = { "ec2:SourceInstanceArn" = aws_instance.app.arn }
    NumericGreaterThanEquals = { "ec2:RoleDelivery" = "2.0" }
  }
}

resource "aws_iam_role" "loan_export" {
  count                = var.enable_loan_export_iam ? 1 : 0
  name                 = local.loan_export_role_name
  description          = "LibraFlow date-based PROD loan export"
  permissions_boundary = data.aws_iam_policy.boundary.arn

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { AWS = aws_iam_role.app.arn }
      Condition = local.loan_export_host_conditions
    }]
  })

  tags = { Name = local.loan_export_role_name }
}

resource "aws_iam_role_policy" "loan_export_host" {
  count = length(aws_iam_role.loan_export)
  name  = "${local.name_prefix}-policy-assume-loan-export"
  role  = aws_iam_role.app.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Resource  = aws_iam_role.loan_export[0].arn
      Condition = local.loan_export_host_conditions
    }]
  })
}

resource "aws_iam_role_policy" "loan_export" {
  count = length(aws_iam_role.loan_export)
  name  = "${local.name_prefix}-policy-loan-export"
  role  = aws_iam_role.loan_export[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "CreateNewExportFiles"
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = local.loan_export_raw_objects
        Condition = {
          StringEquals = { "s3:if-none-match" = "*", "s3:x-amz-server-side-encryption" = "AES256" }
        }
      },
      {
        Sid      = "ReadDailyFileChecksum"
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = local.loan_export_raw_objects
      },
      {
        Sid      = "ReadDatabricksToken"
        Effect   = "Allow"
        Action   = "ssm:GetParameter"
        Resource = "arn:aws:ssm:${local.aws_region}:${var.aws_account_id}:${local.loan_export_token_path}"
      },
    ]
  })
}

output "loan_export_role_arn" {
  description = "Dedicated PROD loan export role assumed by the existing EC2 host."
  value       = one(aws_iam_role.loan_export[*].arn)
}
