# -----------------------------------------------------------------------------
# Compute Module — Input Variables
# -----------------------------------------------------------------------------

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev, uat, staging, prod)"
  type        = string
}

variable "raw_bucket_name" {
  description = "Name of the Raw Store S3 bucket"
  type        = string
}

variable "raw_bucket_arn" {
  description = "ARN of the Raw Store S3 bucket"
  type        = string
}

variable "wiki_bucket_name" {
  description = "Name of the Wiki Store S3 bucket"
  type        = string
}

variable "wiki_bucket_arn" {
  description = "ARN of the Wiki Store S3 bucket"
  type        = string
}

variable "metadata_table_name" {
  description = "Name of the Metadata Store DynamoDB table"
  type        = string
}

variable "metadata_table_arn" {
  description = "ARN of the Metadata Store DynamoDB table"
  type        = string
}

variable "model_id" {
  description = "Amazon Bedrock model ID for LLM operations"
  type        = string
}

variable "max_file_size_mb" {
  description = "Maximum allowed file size for uploads in megabytes"
  type        = number
}

variable "stale_threshold_days" {
  description = "Number of days after which a wiki page is considered stale"
  type        = number
}
