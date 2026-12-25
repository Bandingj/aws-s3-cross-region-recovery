output "primary_bucket" {
  value = module.primary.name
}

output "recovery_bucket" {
  value = module.recovery.name
}

output "primary_region" {
  value = var.primary_region
}

output "recovery_region" {
  value = var.recovery_region
}

output "account_id" {
  description = "Used by the lab drill to verify the bucket owner."
  value       = data.aws_caller_identity.current.account_id
}

output "replication_prefix" {
  value = var.replication_prefix
}
