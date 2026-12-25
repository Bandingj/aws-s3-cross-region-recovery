variable "name" {
  description = "Lowercase name prefix for the lab's resources."
  type        = string
  default     = "s3-recovery-lab"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,18}[a-z0-9]$", var.name))
    error_message = "Use 3 to 20 lowercase letters, digits, or hyphens, beginning with a letter and ending with a letter or digit."
  }
}

variable "primary_region" {
  description = "AWS Region that receives writes."
  type        = string
  default     = "us-east-1"
}

variable "recovery_region" {
  description = "AWS Region that receives replicas and serves recovery reads."
  type        = string
  default     = "us-west-2"

  validation {
    condition     = var.recovery_region != var.primary_region
    error_message = "The recovery Region must differ from the primary Region."
  }
}

variable "replication_prefix" {
  description = "Object-key prefix covered by the replication rule and role."
  type        = string
  default     = "recovery-drill/"

  validation {
    condition     = can(regex("^[a-zA-Z0-9][a-zA-Z0-9/_-]*/$", var.replication_prefix))
    error_message = "The prefix must start with a letter or digit, finish with a slash, and contain no IAM wildcard characters."
  }
}
