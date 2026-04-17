# -----------------------------------------------------------------------------
# Raw Store outputs
# -----------------------------------------------------------------------------
output "raw_bucket_name" {
  description = "Name of the Raw Store S3 bucket"
  value       = aws_s3_bucket.raw.id
}

output "raw_bucket_arn" {
  description = "ARN of the Raw Store S3 bucket"
  value       = aws_s3_bucket.raw.arn
}

# -----------------------------------------------------------------------------
# Wiki Store outputs
# -----------------------------------------------------------------------------
output "wiki_bucket_name" {
  description = "Name of the Wiki Store S3 bucket"
  value       = aws_s3_bucket.wiki.id
}

output "wiki_bucket_arn" {
  description = "ARN of the Wiki Store S3 bucket"
  value       = aws_s3_bucket.wiki.arn
}

# -----------------------------------------------------------------------------
# Frontend Hosting outputs
# -----------------------------------------------------------------------------
output "frontend_bucket_name" {
  description = "Name of the Frontend hosting S3 bucket"
  value       = aws_s3_bucket.frontend.id
}

output "frontend_bucket_arn" {
  description = "ARN of the Frontend hosting S3 bucket"
  value       = aws_s3_bucket.frontend.arn
}

output "frontend_bucket_regional_domain" {
  description = "Regional domain name of the Frontend S3 bucket (for CloudFront OAC origin)"
  value       = aws_s3_bucket.frontend.bucket_regional_domain_name
}

# -----------------------------------------------------------------------------
# Metadata Store outputs
# -----------------------------------------------------------------------------
output "metadata_table_name" {
  description = "Name of the Metadata Store DynamoDB table"
  value       = aws_dynamodb_table.metadata.name
}

output "metadata_table_arn" {
  description = "ARN of the Metadata Store DynamoDB table"
  value       = aws_dynamodb_table.metadata.arn
}
