variable "project_name" {
  description = "Prefix used for every resource name."
  type        = string
  default     = "order-pipeline"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)."
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod."
  }
}

variable "aws_region" {
  description = "AWS region to deploy into."
  type        = string
  default     = "us-east-1"
}

variable "log_retention_days" {
  description = "CloudWatch log retention for Lambda and API logs."
  type        = number
  default     = 14
}

variable "quarantine_retention_days" {
  description = "How long rejected-row files are kept in S3."
  type        = number
  default     = 30
}

variable "alarm_email" {
  description = "Optional email address for CloudWatch alarm notifications. Leave empty to skip."
  type        = string
  default     = ""
}
