variable "enable_backup_bucket" {
  description = "Keep the dedicated LibraFlow PROD backup bucket in the protected state after approval."
  type        = bool
  default     = false
}

variable "enable_backup_host_s3_access" {
  description = "Allow the existing PROD host to upload and verify scheduled backup objects."
  type        = bool
  default     = false

  validation {
    condition     = !var.enable_backup_host_s3_access || var.enable_backup_bucket
    error_message = "Enable the existing backup bucket before granting scheduled backup access."
  }
}

module "backup_bucket" {
  source      = "../modules/s3-raw"
  count       = var.enable_backup_bucket ? 1 : 0
  bucket_name = "${local.name_prefix}-s3-backup"
}

resource "aws_s3_bucket_policy" "backup_tls" {
  count  = length(module.backup_bucket)
  bucket = module.backup_bucket[count.index].bucket_name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "RequireTLS"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [module.backup_bucket[count.index].bucket_arn, "${module.backup_bucket[count.index].bucket_arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })

  depends_on = [module.backup_bucket]
}

resource "aws_iam_role_policy" "app_backup" {
  count = var.enable_backup_host_s3_access ? 1 : 0
  name  = "${local.name_prefix}-policy-backup-objects"
  role  = aws_iam_role.app.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [for action in ["s3:PutObject", "s3:GetObject"] : {
      Effect   = "Allow"
      Action   = action
      Resource = "${module.backup_bucket[0].bucket_arn}/prod/libraflow/libraflow-prod-*.tar"
      Condition = { StringEquals = merge({
        "aws:RequestedRegion" = local.aws_region
        "s3:ResourceAccount"  = var.aws_account_id
      }, action == "s3:PutObject" ? { "s3:x-amz-server-side-encryption" = "AES256" } : {}) }
    }]
  })
}
