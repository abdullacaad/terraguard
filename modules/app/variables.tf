variable "environment" {
  description = "Deployment environment."
  type        = string

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod."
  }
}

variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.name_prefix))
    error_message = "name_prefix must be 3-31 characters: lowercase letters, digits and hyphens."
  }
}

variable "bucket_suffix" {
  description = "Suffix that keeps the S3 bucket name globally unique."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9-]{3,20}$", var.bucket_suffix))
    error_message = "bucket_suffix must be 3-20 characters: lowercase letters, digits and hyphens."
  }
}

variable "log_retention_days" {
  description = "CloudWatch log retention in days."
  type        = number

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30, 60, 90, 180, 365, 400, 545, 731], var.log_retention_days)
    error_message = "log_retention_days must be a retention value that CloudWatch Logs accepts."
  }
}

variable "deletion_protection" {
  description = "Protect the DynamoDB table against deletion."
  type        = bool
  default     = false
}

variable "max_receive_count" {
  description = "Receives before a message moves to the dead-letter queue."
  type        = number
  default     = 5

  validation {
    condition     = var.max_receive_count >= 1 && var.max_receive_count <= 100 && floor(var.max_receive_count) == var.max_receive_count
    error_message = "max_receive_count must be a whole number from 1 to 100."
  }
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)

  validation {
    condition     = alltrue([for k in ["Project", "Environment", "ManagedBy"] : contains(keys(var.tags), k)])
    error_message = "tags must include Project, Environment and ManagedBy."
  }
}
