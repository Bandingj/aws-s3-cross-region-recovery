# AWS S3 Cross-Region Recovery

Maintained by [Banding Drammeh Jawara](https://github.com/Bandingj).

[![Validate recovery lab](https://github.com/Bandingj/aws-s3-cross-region-recovery/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/Bandingj/aws-s3-cross-region-recovery/actions/workflows/validate.yml)

## Problem and solution

An outage in the primary AWS Region can make stored files inaccessible. The recovery team needs a copy in a second Region and a repeatable way to check that it can read that copy.

This lab uses Terraform to configure two private, versioned S3 buckets and replicate new object versions across Regions. A recovery drill uploads a sample file, waits for replication, downloads the exact replica version, and compares its bytes with the original. It records how long replication and retrieval take.

GitHub Actions verifies the Terraform configuration and drill logic with mocked AWS resources. The runbook gives the steps for measuring recovery in an AWS sandbox.

## Architecture

[![AWS S3 cross-region recovery architecture showing Terraform, the IAM replication role, a primary bucket, a recovery bucket, and the paths for writing, replicating, and reading an object.](docs/architecture/s3-recovery-architecture.png)](docs/architecture/s3-recovery-architecture.svg)

1. **Provision both Regions.** The same Terraform module configures a primary bucket in `us-east-1` and a recovery bucket in `us-west-2` by default. Both buckets use versioning, SSE-S3 encryption, bucket-owner-enforced ownership, and all four S3 public access blocks.
2. **Authorize replication.** S3 assumes an IAM role that reads source versions and writes to the configured prefix on the destination bucket.
3. **Replicate new versions.** The rule processes new object versions under `recovery-drill/`. It leaves delete markers disabled. Historical versions require a Batch Replication workflow.
4. **Verify recovery.** The drill polls the uploaded version, reads the corresponding replica, and compares the files byte for byte.

## Validate locally

1. **Clone the repository.** Install Terraform 1.14 or newer and Python 3.9 or newer.

   ```bash
   git clone https://github.com/Bandingj/aws-s3-cross-region-recovery.git
   cd aws-s3-cross-region-recovery
   terraform version
   python3 --version
   ```

2. **Initialize and check Terraform.** Initialization downloads the AWS provider from the Terraform registry.

   ```bash
   terraform init -backend=false
   terraform fmt -check -recursive
   terraform validate
   ```

   **Checkpoint:** Terraform reports that the configuration is valid.

3. **Run the test suites.** The Terraform tests use mocked providers. The Python tests cover success, failure, timeout, and the recovery read.

   ```bash
   terraform test
   python3 -m unittest discover -s tests -p 'test_*.py'
   ```

   **Checkpoint:** Two Terraform tests and four Python tests pass. The same checks run in [GitHub Actions](https://github.com/Bandingj/aws-s3-cross-region-recovery/actions/workflows/validate.yml).

## Run the AWS sandbox exercise

The [recovery runbook](docs/runbook.md) takes you from account verification and Terraform plan review through bucket checks, a timed drill, troubleshooting, and version-aware cleanup. It includes a diagram of the recovery sequence and the expected result at each step.

The measurements describe one object in a same-account storage recovery drill. Application-level recovery time and recovery point objectives require workload-level measurements.

## Repository map

| Path | Purpose |
| --- | --- |
| [`main.tf`](main.tf) | Regional bucket modules, replication role, and S3 replication rule |
| [`modules/private-bucket/`](modules/private-bucket/) | Versioning, ownership, encryption, and public access controls |
| [`scripts/recovery_drill.py`](scripts/recovery_drill.py) | Upload, status polling, version-specific recovery read, and byte comparison |
| [`tests/`](tests/) | Mocked Terraform tests and Python drill tests |
| [`docs/runbook.md`](docs/runbook.md) | Deployment, verification, troubleshooting, and cleanup |

The architecture images are available as PNGs and editable SVGs in [`docs/architecture/`](docs/architecture/).
