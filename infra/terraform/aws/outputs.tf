output "bucket_name" {
  description = "Name of the raw loan data bucket."
  value       = module.raw_data.bucket_name
}

output "bucket_arn" {
  description = "ARN of the raw loan data bucket."
  value       = module.raw_data.bucket_arn
}

output "bucket_region" {
  description = "AWS region of the raw loan data bucket."
  value       = module.raw_data.bucket_region
}
