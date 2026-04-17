variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev, uat, staging, prod)"
  type        = string
}

variable "frontend_bucket_name" {
  description = "Name (ID) of the Frontend hosting S3 bucket"
  type        = string
}

variable "frontend_bucket_arn" {
  description = "ARN of the Frontend hosting S3 bucket"
  type        = string
}

variable "frontend_bucket_regional_domain" {
  description = "Regional domain name of the Frontend S3 bucket (used as CloudFront origin)"
  type        = string
}
