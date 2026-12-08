variable "aws_account_id" {
  description = "AWS account ID assigned to trainee 30260."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "Provide the assigned 12-digit AWS account ID."
  }
}

variable "state_bucket_name" {
  description = "Dedicated project state bucket. Use a numbered suffix if the default is unavailable and BJIT approves an alternative."
  type        = string
  default     = "trainee-30260-libraflow-s3-iac-state"
  nullable    = false

  validation {
    condition     = can(regex("^trainee-30260-libraflow-s3-iac-state(-([0-9][1-9]|[1-9]0))?$", var.state_bucket_name))
    error_message = "Use trainee-30260-libraflow-s3-iac-state with an optional number from 01 to 99."
  }
}

variable "state_operator_arn" {
  description = "Approved IAM user or role ARN for state access. For role sessions use the underlying IAM role ARN."
  type        = string
  nullable    = false

  validation {
    condition = can(regex(
      "^arn:aws:iam::${var.aws_account_id}:(user|role)/[A-Za-z0-9+=,.@_/-]+$",
      var.state_operator_arn
    ))
    error_message = "Provide an IAM user or role ARN from the assigned AWS account."
  }
}
