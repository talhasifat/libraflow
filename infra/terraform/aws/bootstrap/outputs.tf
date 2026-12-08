output "state_bucket_name" {
  description = "Dedicated S3 bucket for the production foundation backend."
  value       = aws_s3_bucket.state.id
}

output "state_bucket_arn" {
  description = "ARN of the dedicated production state bucket for scoped IAM access."
  value       = aws_s3_bucket.state.arn
}
