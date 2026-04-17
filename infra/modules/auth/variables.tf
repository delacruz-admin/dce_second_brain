variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev, uat, staging, prod)"
  type        = string
}

variable "cloudfront_url" {
  description = "CloudFront distribution URL for production callback/logout URLs"
  type        = string
  default     = ""
}

variable "rest_api_id" {
  description = "API Gateway REST API ID for attaching the Cognito Authorizer"
  type        = string
}
