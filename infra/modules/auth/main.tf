# -----------------------------------------------------------------------------
# Cognito Auth Module
# Defines the User Pool, Client, and Domain for Second Brain authentication.
# -----------------------------------------------------------------------------

data "aws_region" "current" {}

locals {
  # Callback and logout URLs for dev (localhost) and prod (CloudFront)
  localhost_callback = "http://localhost:5173/callback"
  localhost_logout   = "http://localhost:5173/"

  # Only include CloudFront URLs when a distribution URL is provided
  callback_urls = compact([
    local.localhost_callback,
    var.cloudfront_url != "" ? "https://${var.cloudfront_url}/callback" : "",
  ])

  logout_urls = compact([
    local.localhost_logout,
    var.cloudfront_url != "" ? "https://${var.cloudfront_url}/" : "",
  ])
}

# -----------------------------------------------------------------------------
# Cognito User Pool — email-based sign-up with password policy
# -----------------------------------------------------------------------------
resource "aws_cognito_user_pool" "main" {
  name = "${var.project_name}-${var.environment}"

  # Email-based sign-up
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]

  # Password policy
  password_policy {
    minimum_length                   = 8
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = true
    temporary_password_validity_days = 7
  }

  # Schema: email is required
  schema {
    name                     = "email"
    attribute_data_type      = "String"
    required                 = true
    mutable                  = true
    developer_only_attribute = false

    string_attribute_constraints {
      min_length = 1
      max_length = 256
    }
  }

  # Account recovery via verified email
  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  tags = {
    Component = "auth"
  }
}

# -----------------------------------------------------------------------------
# Cognito User Pool Client — implicit OAuth flow, no secret
# -----------------------------------------------------------------------------
resource "aws_cognito_user_pool_client" "main" {
  name         = "${var.project_name}-${var.environment}-client"
  user_pool_id = aws_cognito_user_pool.main.id

  # No client secret (public client for SPA)
  generate_secret = false

  # OAuth configuration — implicit flow for Hosted UI
  allowed_oauth_flows                  = ["implicit"]
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_scopes                 = ["openid", "email", "profile"]
  supported_identity_providers         = ["COGNITO"]

  # Callback and logout URLs for dev and prod
  callback_urls = local.callback_urls
  logout_urls   = local.logout_urls

  # Token validity
  id_token_validity      = 1
  access_token_validity  = 1
  refresh_token_validity = 30

  token_validity_units {
    id_token      = "hours"
    access_token  = "hours"
    refresh_token = "days"
  }

  # Prevent user-existence errors from leaking
  prevent_user_existence_errors = "ENABLED"
}

# -----------------------------------------------------------------------------
# Cognito User Pool Domain — hosted sign-in UI
# -----------------------------------------------------------------------------
resource "aws_cognito_user_pool_domain" "main" {
  domain       = "${var.project_name}-${var.environment}"
  user_pool_id = aws_cognito_user_pool.main.id
}

# -----------------------------------------------------------------------------
# API Gateway Cognito Authorizer — validates JWTs on protected endpoints
# -----------------------------------------------------------------------------
resource "aws_api_gateway_authorizer" "cognito" {
  name            = "${var.project_name}-${var.environment}-cognito-authorizer"
  rest_api_id     = var.rest_api_id
  type            = "COGNITO_USER_POOLS"
  provider_arns   = [aws_cognito_user_pool.main.arn]
  identity_source = "method.request.header.Authorization"
}
