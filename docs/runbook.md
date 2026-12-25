# S3 recovery runbook

[![Recovery drill workflow showing upload, replication wait, replica read, byte verification, and failure handling.](architecture/s3-recovery-drill.png)](architecture/s3-recovery-drill.svg)

## 1. Confirm the sandbox account and Regions

Run these commands from the repository root after completing the [local checks](../README.md#validate-locally). Use AWS CLI v2 and an AWS sandbox account with both Regions enabled. The provisioning identity needs permissions to configure the lab's S3 resources, create the replication role, and pass the role to S3. The drill identity needs read and write access to the lab buckets.

Select the profile or IAM role you use for the sandbox, then confirm the account.

```bash
aws sts get-caller-identity
cp terraform.tfvars.example terraform.tfvars
```

Edit `terraform.tfvars` to choose the resource prefix, primary Region, recovery Region, and object-key prefix. The Regions must differ.

**Checkpoint:** The CLI account is the intended sandbox, and the two Regions in `terraform.tfvars` are enabled there. S3 charges can include requests, storage, and inter-Region data transfer. [AWS S3 pricing](https://aws.amazon.com/s3/pricing/)

## 2. Review and apply the Terraform plan

```bash
terraform plan -out=recovery.tfplan
terraform show -no-color recovery.tfplan
```

Verify that the plan creates one private bucket in each Region, enables versioning on both, grants permissions for the two bucket ARNs and the configured object prefix, and disables delete-marker replication. Then apply the reviewed plan.

```bash
terraform apply recovery.tfplan
terraform output
```

**Checkpoint:** Terraform returns the primary and recovery bucket names and Regions, the account ID, and the replication prefix.

## 3. Check bucket versioning and the replication rule

Use the Terraform outputs for your stack.

```bash
PRIMARY="$(terraform output -raw primary_bucket)"
RECOVERY="$(terraform output -raw recovery_bucket)"
PRIMARY_REGION="$(terraform output -raw primary_region)"
RECOVERY_REGION="$(terraform output -raw recovery_region)"
ACCOUNT="$(terraform output -raw account_id)"

aws s3api get-bucket-versioning --bucket "$PRIMARY" --region "$PRIMARY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --query Status --output text
aws s3api get-bucket-versioning --bucket "$RECOVERY" --region "$RECOVERY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --query Status --output text
aws s3api get-bucket-replication --bucket "$PRIMARY" --region "$PRIMARY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --query 'ReplicationConfiguration.Rules[0]'
```

**Checkpoint:** Both versioning calls return `Enabled`. The replication rule shows the recovery bucket ARN, configured key prefix, and disabled delete-marker replication.

## 4. Run the recovery drill and record the result

```bash
python3 scripts/recovery_drill.py --timeout 900 --interval 10
```

The drill generates a small test file, uploads it under a unique key, waits for the source version to report `COMPLETED`, and downloads the destination version with status `REPLICA`.

**Checkpoint:** The final JSON contains `bytes_match: true`, the source and recovery version IDs, and measured replication and recovery-read times. Record the key and both version IDs for cleanup.

Replication can finish between polls. The observed replication time includes upload and polling delay. The recovery-read time measures the replica lookup, download, and byte comparison.

## 5. Investigate failures

| Observation | Check |
| --- | --- |
| Source status is missing | Check that the key starts with the replication prefix and that the object was written after the rule was enabled. |
| Source status stays `PENDING` | Confirm both Regions, both bucket versioning settings, and the rule state. Inspect the existing object before repeating the drill. |
| Source status is `FAILED` | Check the role trust policy, the two bucket ARNs, and the role's source and destination object permissions. |
| AWS reports access denied | Confirm the profile, account, Region, and operator permissions. The drill supplies the expected bucket owner on each request. |
| Replica lookup or byte check fails | Keep the recorded key and versions. Verify the destination bucket, exact version, and read permissions. |

See the [S3 replication status reference](https://docs.aws.amazon.com/AmazonS3/latest/userguide/replication-status.html) for the meaning of each state.

## 6. Remove the lab

The buckets use `force_destroy = false` so Terraform stops if versions or delete markers are present. Delete only the recorded versions in your dedicated lab after reviewing the version listings. If you have restarted your shell, rerun the output assignments from [step 3](#3-check-bucket-versioning-and-the-replication-rule).

```bash
KEY='paste-the-key-from-your-drill'

aws s3api list-object-versions --bucket "$PRIMARY" --region "$PRIMARY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --prefix "$KEY"
aws s3api list-object-versions --bucket "$RECOVERY" --region "$RECOVERY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --prefix "$KEY"
```

Use the actual version IDs shown for that exact key. Repeat the listing and deletion for any additional lab test versions or delete markers you intend to remove.

```bash
SOURCE_VERSION='paste-the-source-version'
RECOVERY_VERSION='paste-the-recovery-version'

aws s3api delete-object --bucket "$PRIMARY" --region "$PRIMARY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --key "$KEY" --version-id "$SOURCE_VERSION"
aws s3api delete-object --bucket "$RECOVERY" --region "$RECOVERY_REGION" \
  --expected-bucket-owner "$ACCOUNT" --key "$KEY" --version-id "$RECOVERY_VERSION"

terraform plan -destroy -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
terraform apply cleanup.tfplan
```

**Checkpoint:** Terraform reports that the lab resources were destroyed.

## Service references

- [S3 cross-Region replication requirements](https://docs.aws.amazon.com/AmazonS3/latest/userguide/replication-requirements.html)
- [S3 replication IAM permissions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/setting-repl-config-perm-overview.html)
