output "bucket_name" {
  description = "Name of the raw data bucket."
  value       = aws_s3_bucket.raw.id
}

output "bucket_arn" {
  description = "ARN of the raw data bucket."
  value       = aws_s3_bucket.raw.arn
}

output "bucket_region" {
  description = "AWS region of the raw data bucket."
  value       = aws_s3_bucket.raw.region
}
