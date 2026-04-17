# -----------------------------------------------------------------------------
# API Gateway Module — Input Variables
# -----------------------------------------------------------------------------

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev, uat, staging, prod)"
  type        = string
}

variable "authorizer_id" {
  description = "Cognito Authorizer ID for protecting API methods"
  type        = string
}

variable "user_pool_arn" {
  description = "ARN of the Cognito User Pool (used by the authorizer)"
  type        = string
}

variable "ingest_invoke_arn" {
  description = "Invoke ARN of the Ingest Lambda function"
  type        = string
}

variable "ingest_function_name" {
  description = "Name of the Ingest Lambda function (for lambda permission)"
  type        = string
}

variable "query_invoke_arn" {
  description = "Invoke ARN of the Query Lambda function"
  type        = string
}

variable "query_function_name" {
  description = "Name of the Query Lambda function (for lambda permission)"
  type        = string
}

variable "lint_invoke_arn" {
  description = "Invoke ARN of the Lint Lambda function"
  type        = string
}

variable "lint_function_name" {
  description = "Name of the Lint Lambda function (for lambda permission)"
  type        = string
}
