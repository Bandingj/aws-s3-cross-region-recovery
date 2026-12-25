# Recovery drill runbook

## Implementation

1. Configure separate AWS provider contexts for the primary and recovery Regions.
2. Provision the private-bucket module in both Regions. Enable versioning, enforce bucket ownership, block public access, and use SSE-S3.
3. Grant S3 permission to read source object versions and replicate objects and tags under the configured prefix. Scope the IAM policy to the two bucket ARNs.
4. Create the replication rule only after both bucket modules and the role policy are ready. Keep delete-marker replication disabled.
5. Write one unique object, poll the source version, then read the exact replica version and compare bytes.

The implementation uses live S3 replication. Use a separately reviewed S3 Batch Replication workflow if existing source versions need to be copied. Cross-account recovery, KMS key management, and application traffic switching are separate designs. [S3 replication requirements](https://docs.aws.amazon.com/AmazonS3/latest/userguide/replication-requirements.html) · [Replication IAM permissions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/setting-repl-config-perm-overview.html)

## Expected sequence

```mermaid
sequenceDiagram
    participant Operator
    participant Primary as Primary S3
    participant Recovery as Recovery S3
    Operator->>Primary: Put one object under the lab prefix
    Primary-->>Operator: Source version ID
    par Asynchronous replication
        Primary-->>Recovery: Copy the object version
    and Check the source
        loop Until completed, failed, or timed out
            Operator->>Primary: HEAD the exact source version
            Primary-->>Operator: Replication status
        end
    end
    Operator->>Recovery: HEAD the replica, then GET its version
    Recovery-->>Operator: Replica version and object bytes
    Operator->>Operator: Compare bytes and record elapsed times
```

Replication can reach the recovery bucket before the next status poll. Observed replication time includes upload and polling delay. The recovery read excludes any switch of application traffic.

## Troubleshooting

| Observation | Check |
| --- | --- |
| Source status is missing | Confirm the upload happened after the rule was enabled and the key begins with the replication prefix. |
| Source status remains `PENDING` | Check both Regions and bucket versioning. Retain the existing key while investigating, and inspect its exact version on both buckets. |
| Source status is `FAILED` | Review the replication role and both bucket ARNs. Confirm S3 can assume the role and write to the destination prefix. |
| AWS reports access denied | Confirm the account, Region, AWS profile, and operator permissions. The drill supplies the expected bucket owner on every S3 request. |
| Replica exists but the drill fails | Check the destination version and read permissions. Preserve the reported key for investigation. |

Use the [S3 replication status reference](https://docs.aws.amazon.com/AmazonS3/latest/userguide/replication-status.html) to interpret source and replica statuses.

## Remove the lab

The buckets use `force_destroy = false` so Terraform stops if versions or delete markers are present. Only delete versions in a dedicated lab stack after you no longer need its data. Run these commands from the Terraform root.

```bash
PRIMARY="$(terraform output -raw primary_bucket)"
RECOVERY="$(terraform output -raw recovery_bucket)"
PRIMARY_REGION="$(terraform output -raw primary_region)"
RECOVERY_REGION="$(terraform output -raw recovery_region)"
ACCOUNT="$(terraform output -raw account_id)"
KEY='paste-the-key-from-your-drill'

aws s3api list-object-versions --bucket "$PRIMARY" --region "$PRIMARY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --prefix "$KEY"
aws s3api list-object-versions --bucket "$RECOVERY" --region "$RECOVERY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --prefix "$KEY"
```

After reviewing those lists, use the actual version IDs from your output. Repeat for any additional lab versions or delete markers left by previous runs.

```bash
SOURCE_VERSION='paste-the-source-version'
RECOVERY_VERSION='paste-the-recovery-version'

aws s3api delete-object --bucket "$PRIMARY" --region "$PRIMARY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --key "$KEY" --version-id "$SOURCE_VERSION"
aws s3api delete-object --bucket "$RECOVERY" --region "$RECOVERY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --key "$KEY" --version-id "$RECOVERY_VERSION"

terraform plan -destroy -out=cleanup.tfplan
terraform apply cleanup.tfplan
```
