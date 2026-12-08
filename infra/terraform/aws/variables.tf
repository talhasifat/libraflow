variable "aws_region" {
  description = "Single AWS region selected for LibraFlow."
  type        = string
  nullable    = false

  validation {
    condition     = length(trimspace(var.aws_region)) > 0
    error_message = "Provide the AWS region selected for LibraFlow."
  }
}

variable "aws_account_id" {
  description = "AWS account ID assigned to trainee 30260."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "Provide the 12-digit assigned AWS account ID."
  }
}

