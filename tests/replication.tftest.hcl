mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "123456789012"
    }
  }

  mock_data "aws_partition" {
    defaults = {
      dns_suffix = "amazonaws.com"
    }
  }
}

mock_provider "aws" {
  alias = "recovery"
}

run "replication_targets_the_recovery_bucket" {
  command = plan

  override_resource {
    target          = module.primary.aws_s3_bucket.this
    override_during = plan
    values = {
      id  = "lab-primary"
      arn = "arn:aws:s3:::lab-primary"
    }
  }

  override_resource {
    target          = module.recovery.aws_s3_bucket.this
    override_during = plan
    values = {
      id  = "lab-recovery"
      arn = "arn:aws:s3:::lab-recovery"
    }
  }

  assert {
    condition     = aws_s3_bucket_replication_configuration.recovery.bucket == "lab-primary" && aws_s3_bucket_replication_configuration.recovery.rule[0].destination[0].bucket == "arn:aws:s3:::lab-recovery"
    error_message = "Replication must run from the primary bucket to the recovery bucket."
  }

  assert {
    condition     = aws_s3_bucket_replication_configuration.recovery.rule[0].filter[0].prefix == "recovery-drill/" && aws_s3_bucket_replication_configuration.recovery.rule[0].delete_marker_replication[0].status == "Disabled"
    error_message = "Replication must be limited to the lab prefix and omit delete markers."
  }

  assert {
    condition     = jsondecode(aws_iam_role_policy.replication.policy).Statement[2].Resource == "arn:aws:s3:::lab-recovery/recovery-drill/*"
    error_message = "The role must write only within the configured recovery prefix."
  }
}

run "reject_same_region" {
  command = plan

  variables {
    primary_region  = "us-east-1"
    recovery_region = "us-east-1"
  }

  expect_failures = [var.recovery_region]
}
