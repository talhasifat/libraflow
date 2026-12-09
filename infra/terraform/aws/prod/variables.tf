variable "aws_account_id" {
  description = "AWS account ID assigned to trainee 30260."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "Provide the assigned 12-digit AWS account ID."
  }
}

variable "permissions_boundary_arn" {
  description = "Verified ARN of the existing BJIT permissions boundary, including its IAM path if present."
  type        = string
  nullable    = false

  validation {
    condition = can(regex(
      "^arn:aws:iam::${var.aws_account_id}:policy/(.*/)?BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY$",
      var.permissions_boundary_arn
    ))
    error_message = "Provide the exact BJIT boundary policy ARN from the assigned AWS account."
  }
}

variable "vpc_cidr" {
  description = "Approved canonical IPv4 VPC range. The proposed range is 10.60.0.0/16."
  type        = string
  nullable    = false

  validation {
    condition = try(
      cidrnetmask(var.vpc_cidr) != "" &&
      cidrhost(var.vpc_cidr, 0) == split("/", var.vpc_cidr)[0] &&
      contains(range(16, 29), tonumber(split("/", var.vpc_cidr)[1])),
      false
    )
    error_message = "Use a canonical IPv4 VPC CIDR with a prefix length from /16 to /28."
  }
}

variable "public_subnet_cidr" {
  description = "Approved canonical IPv4 range for the single public subnet."
  type        = string
  nullable    = false

  validation {
    condition = try(
      cidrnetmask(var.public_subnet_cidr) != "" &&
      cidrhost(var.public_subnet_cidr, 0) == split("/", var.public_subnet_cidr)[0] &&
      contains(range(16, 29), tonumber(split("/", var.public_subnet_cidr)[1])),
      false
    )
    error_message = "Use a canonical IPv4 subnet CIDR with a prefix length from /16 to /28."
  }
}

variable "availability_zone" {
  description = "Ohio availability zone for the public subnet. Verify that it is available in the assigned account."
  type        = string
  default     = "us-east-2a"
  nullable    = false

  validation {
    condition     = contains(["us-east-2a", "us-east-2b", "us-east-2c"], var.availability_zone)
    error_message = "Choose us-east-2a, us-east-2b or us-east-2c."
  }
}

variable "additional_reserved_cidrs" {
  description = "Additional assigned office, VPN, DEV or AWS IPv4 networks to exclude from the production VPC."
  type        = set(string)
  default     = []
  nullable    = false

  validation {
    condition = alltrue([
      for cidr in var.additional_reserved_cidrs : try(
        cidrnetmask(cidr) != "" && cidrhost(cidr, 0) == split("/", cidr)[0],
        false
      )
    ])
    error_message = "Additional reserved networks must use canonical IPv4 CIDR notation."
  }
}

variable "office_cidr_blocks" {
  description = "Approved public IPv4 egress CIDRs of the office network. Use /32 for a single address."
  type        = set(string)
  default     = []
  nullable    = false

  validation {
    condition = alltrue([
      for cidr in var.office_cidr_blocks : try(
        cidrnetmask(cidr) != "" &&
        cidrhost(cidr, 0) == split("/", cidr)[0] &&
        tonumber(split("/", cidr)[1]) > 0,
        false
      )
    ])
    error_message = "Provide canonical IPv4 CIDRs for the approved office ranges. A /0 source is forbidden."
  }
}

variable "enable_office_http" {
  description = "Enable inbound TCP 80 from office_cidr_blocks for the approved HTTP application or connectivity test."
  type        = bool
  default     = false
  nullable    = false
}

variable "enable_office_https" {
  description = "Enable inbound TCP 443 from office_cidr_blocks after trusted application TLS is ready."
  type        = bool
  default     = false
  nullable    = false
}
