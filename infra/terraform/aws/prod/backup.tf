variable "enable_backup_bucket" {
  description = "Keep the dedicated LibraFlow PROD backup bucket in the protected state after approval."
  type        = bool
  default     = false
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
