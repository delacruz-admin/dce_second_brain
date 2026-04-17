# =============================================================================
# Stack Outputs
# Exposes key resource identifiers for scripting, CI/CD, and frontend config.
# =============================================================================

# -----------------------------------------------------------------------------
# CDN
# -----------------------------------------------------------------------------
output "cloudfront_url" {
  description = "CloudFront distribution URL for the frontend SPA"
  value       = module.cdn.cloudfront_url
}

output "cloudfront_distribution_id" {
  description = "CloudFront distribution ID (used for cache invalidation)"
  value       = module.cdn.distribution_id
}

# -----------------------------------------------------------------------------
# API
# -----------------------------------------------------------------------------
output "api_url" {
  description = "Base URL of the deployed API Gateway stage"
  value       = module.api.api_url
}

# -----------------------------------------------------------------------------
# Storage — S3 Buckets
# -----------------------------------------------------------------------------
output "raw_bucket_name" {
  description = "Name of the Raw Store S3 bucket"
  value       = module.storage.raw_bucket_name
}

output "wiki_bucket_name" {
  description = "Name of the Wiki Store S3 bucket"
  value       = module.storage.wiki_bucket_name
}

output "frontend_bucket_name" {
  description = "Name of the Frontend hosting S3 bucket"
  value       = module.storage.frontend_bucket_name
}

# -----------------------------------------------------------------------------
# Auth — Cognito
# -----------------------------------------------------------------------------
output "cognito_user_pool_id" {
  description = "Cognito User Pool ID"
  value       = module.auth.user_pool_id
}

output "cognito_user_pool_client_id" {
  description = "Cognito User Pool Client ID"
  value       = module.auth.user_pool_client_id
}

output "cognito_user_pool_domain" {
  description = "Cognito User Pool domain (full URL for Hosted UI)"
  value       = module.auth.user_pool_domain
}
