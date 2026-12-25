data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  tags = {
    Project     = var.name
    Environment = "lab"
    ManagedBy   = "Terraform"
  }
}

module "primary" {
  source = "./modules/private-bucket"

  prefix = "${var.name}-primary-"
  tags   = merge(local.tags, { Role = "primary" })
}

module "recovery" {
  source = "./modules/private-bucket"

  providers = {
    aws = aws.recovery
  }

  prefix = "${var.name}-recovery-"
  tags   = merge(local.tags, { Role = "recovery" })
}

resource "aws_iam_role" "replication" {
  name_prefix = "${var.name}-replication-"
  tags        = local.tags

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "s3.${data.aws_partition.current.dns_suffix}" }
    }]
  })
}

resource "aws_iam_role_policy" "replication" {
  name = "replicate-lab-prefix"
  role = aws_iam_role.replication.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetReplicationConfiguration", "s3:ListBucket"]
        Resource = module.primary.arn
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObjectVersionForReplication",
          "s3:GetObjectVersionAcl",
          "s3:GetObjectVersionTagging",
        ]
        Resource = "${module.primary.arn}/${var.replication_prefix}*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:ReplicateObject", "s3:ReplicateTags"]
        Resource = "${module.recovery.arn}/${var.replication_prefix}*"
      },
    ]
  })
}

resource "aws_s3_bucket_replication_configuration" "recovery" {
  bucket = module.primary.name
  role   = aws_iam_role.replication.arn

  rule {
    id     = "replicate-lab-prefix"
    status = "Enabled"

    filter {
      prefix = var.replication_prefix
    }

    delete_marker_replication {
      status = "Disabled"
    }

    destination {
      bucket = module.recovery.arn
    }
  }

  depends_on = [module.primary, module.recovery, aws_iam_role_policy.replication]
}
