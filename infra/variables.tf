variable "project_name" {
  description = "Project/application identifier used for resource naming and tagging"
  type        = string
}

variable "environment" {
  description = "Deployment stage (dev, uat, staging, prod)"
  type        = string

  validation {
    condition     = contains(["dev", "uat", "staging", "prod"], var.environment)
    error_message = "Environment must be one of: dev, uat, staging, prod."
  }
}

variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
}

variable "owner" {
  description = "Team or individual responsible for the resources"
  type        = string
}

variable "cost_center" {
  description = "Finance cost-center code for billing attribution"
  type        = string
}

variable "model_id" {
  description = "Amazon Bedrock model ID for LLM operations"
  type        = string
  default     = "amazon.nova-lite-v1:0"
}

variable "max_file_size_mb" {
  description = "Maximum allowed file size for uploads in megabytes"
  type        = number
  default     = 10
}

variable "stale_threshold_days" {
  description = "Number of days after which a wiki page is considered stale"
  type        = number
  default     = 90
}
