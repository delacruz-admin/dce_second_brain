provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      Owner       = var.owner
      CostCenter  = var.cost_center
      ManagedBy   = "terraform"
    }
  }
}

# =============================================================================
# Module Instantiation
#
# Dependency order:
#   1. storage  → no deps; provides bucket names/ARNs, table name/ARN
#   2. compute  → needs storage outputs; provides Lambda ARNs/names
#   3. api      → needs compute outputs + auth outputs; provides rest_api_id
#   4. auth     → needs api rest_api_id; provides authorizer_id + user_pool_arn
#   5. cdn      → needs storage frontend bucket outputs; provides cloudfront_url
#
# Circular dependency resolution (api ↔ auth):
#   The api module creates the REST API and accepts authorizer_id as a variable.
#   The auth module creates the Cognito Authorizer using the REST API ID.
#   Terraform resolves this because both are variable references — the REST API
#   resource is created first, then the authorizer, then the methods that
#   reference the authorizer.
# =============================================================================

# -----------------------------------------------------------------------------
# 1. Storage — S3 buckets (Raw, Wiki, Frontend) + DynamoDB metadata table
# -----------------------------------------------------------------------------
module "storage" {
  source = "./modules/storage"

  project_name = var.project_name
  environment  = var.environment
}

# -----------------------------------------------------------------------------
# 2. Compute — Lambda functions (Ingest, Query, Lint) + IAM roles
# -----------------------------------------------------------------------------
module "compute" {
  source = "./modules/compute"

  project_name = var.project_name
  environment  = var.environment

  # Storage outputs
  raw_bucket_name     = module.storage.raw_bucket_name
  raw_bucket_arn      = module.storage.raw_bucket_arn
  wiki_bucket_name    = module.storage.wiki_bucket_name
  wiki_bucket_arn     = module.storage.wiki_bucket_arn
  metadata_table_name = module.storage.metadata_table_name
  metadata_table_arn  = module.storage.metadata_table_arn

  # Configuration
  model_id             = var.model_id
  max_file_size_mb     = var.max_file_size_mb
  stale_threshold_days = var.stale_threshold_days
}

# -----------------------------------------------------------------------------
# 3. API — API Gateway REST API, resources, methods, Lambda integrations
# -----------------------------------------------------------------------------
module "api" {
  source = "./modules/api"

  project_name = var.project_name
  environment  = var.environment

  # Auth outputs (authorizer created by auth module on the same REST API)
  authorizer_id = module.auth.authorizer_id
  user_pool_arn = module.auth.user_pool_arn

  # Compute outputs — Lambda invoke ARNs and function names
  ingest_invoke_arn    = module.compute.ingest_invoke_arn
  ingest_function_name = module.compute.ingest_function_name
  query_invoke_arn     = module.compute.query_invoke_arn
  query_function_name  = module.compute.query_function_name
  lint_invoke_arn      = module.compute.lint_invoke_arn
  lint_function_name   = module.compute.lint_function_name
}

# -----------------------------------------------------------------------------
# 4. Auth — Cognito User Pool, Client, Domain, API Gateway Authorizer
# -----------------------------------------------------------------------------
module "auth" {
  source = "./modules/auth"

  project_name = var.project_name
  environment  = var.environment

  # The REST API ID from the api module — needed to attach the Cognito Authorizer
  rest_api_id = module.api.rest_api_id

  # CloudFront URL for production callback/logout URLs (empty string if CDN not yet available)
  cloudfront_url = module.cdn.cloudfront_url
}

# -----------------------------------------------------------------------------
# 5. CDN — CloudFront distribution with OAC for frontend S3 bucket
# -----------------------------------------------------------------------------
module "cdn" {
  source = "./modules/cdn"

  project_name = var.project_name
  environment  = var.environment

  # Storage outputs — frontend bucket details
  frontend_bucket_name            = module.storage.frontend_bucket_name
  frontend_bucket_arn             = module.storage.frontend_bucket_arn
  frontend_bucket_regional_domain = module.storage.frontend_bucket_regional_domain
}
