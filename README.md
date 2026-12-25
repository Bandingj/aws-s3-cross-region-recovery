# AWS S3 Cross-Region Recovery

Practice recovering data from a second AWS Region. Terraform provisions two private, versioned S3 buckets and a prefix-scoped replication rule. A recovery drill uploads one sample object, waits for S3 to report replication, then downloads the replica and checks its contents byte for byte.

## Architecture

```mermaid
flowchart LR
    W["Recovery drill"] -->|Write a versioned test object| P["Primary S3 bucket"]
    subgraph Primary["Primary AWS Region"]
        P
    end
    subgraph Recovery["Recovery AWS Region"]
        R["Recovery S3 bucket"]
    end
    P -->|Asynchronous replication of the lab prefix| R
    IAM["S3 replication role"] -. authorizes .-> P
    IAM -. authorizes .-> R
    R -->|Read replica and verify bytes| W
```

- Both buckets block public access, use bucket-owner-enforced ownership, and encrypt objects with SSE-S3.
- Live replication applies to new versions under the configured prefix. Delete markers and historical versions are outside the replication rule.
- The drill records observed replication delay and recovery read duration for one object. Application RPO and RTO require workload-level measurements.

See the [operations runbook](docs/runbook.md) for implementation choices, recovery troubleshooting, and version-aware cleanup.

## Validate without an AWS account

Requirements are Terraform 1.14 or newer and Python 3.9 or newer. The first initialization downloads the AWS provider. Terraform uses mocked AWS providers for these tests.

```bash
terraform init -backend=false -lockfile=readonly
terraform fmt -check -recursive
terraform validate
terraform test
python3 -m unittest discover -s tests -p 'test_*.py'
```

## Deploy a sandbox and run a recovery drill

1. Use a sandbox AWS account with two enabled Regions. The deploying identity needs S3 and IAM provisioning permissions, including permission to pass the specific replication role to S3. The identity running the drill needs S3 read and write access to the lab buckets.
2. Select your normal AWS CLI profile or IAM role, then confirm the account.

   ```bash
   aws sts get-caller-identity
   cp terraform.tfvars.example terraform.tfvars
   ```

3. Set the Regions and resource prefix in `terraform.tfvars`. Review the plan before applying. S3 can charge for requests, replicated storage, and cross-Region data transfer. [AWS S3 pricing](https://aws.amazon.com/s3/pricing/)
4. Apply the saved plan, then run one recovery drill.

   ```bash
   terraform plan -out=recovery.tfplan
   terraform apply recovery.tfplan
   python3 scripts/recovery_drill.py --timeout 900 --interval 10
   ```

5. Save the key, version IDs, and measured times from the drill output. Follow the [cleanup steps](docs/runbook.md#remove-the-lab) to delete the dedicated test versions and destroy the stack.

## Verification and scope

The repository includes mocked Terraform plan checks and Python tests for polling, timeouts, replication failure, and the complete read path. The optional live drill exercises S3 object recovery across Regions in one sandbox account.

Inspired by [Dieudonne Akuphe’s multi-region AWS disaster recovery project](https://github.com/akupheaws/Multi-Region-Disaster-Recovery-on-AWS). The Terraform, recovery drill, documentation, and diagrams in this repository were developed independently.
