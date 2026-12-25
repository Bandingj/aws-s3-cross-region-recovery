#!/usr/bin/env python3
"""Measure replication and verify a recovery read of one generated lab object."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from uuid import uuid4


def run_json(arguments):
    result = subprocess.run(arguments, check=True, capture_output=True, text=True, timeout=60)
    return json.loads(result.stdout)


def terraform_outputs():
    return {
        name: output["value"]
        for name, output in run_json(["terraform", "output", "-json"]).items()
    }


def s3(operation, region, account, bucket, key, *arguments):
    return run_json([
        "aws", "s3api", operation, "--no-cli-pager", "--output", "json",
        "--cli-connect-timeout", "8", "--cli-read-timeout", "15",
        "--region", region, "--expected-bucket-owner", account,
        "--bucket", bucket, "--key", key, *arguments,
    ])


def wait_for_replication(read_status, timeout, interval):
    deadline = time.monotonic() + timeout
    while True:
        status = read_status()["ReplicationStatus"]
        if status == "COMPLETED":
            return
        if status == "FAILED":
            raise RuntimeError("S3 reported replication failure. See the runbook for IAM and versioning checks.")
        if status != "PENDING":
            raise RuntimeError(f"Unexpected source replication status: {status!r}.")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("The object is still pending. Inspect its version before running another drill.")
        time.sleep(min(interval, remaining))


def drill(settings, timeout, interval):
    primary = (settings["primary_region"], settings["account_id"], settings["primary_bucket"])
    recovery = (settings["recovery_region"], settings["account_id"], settings["recovery_bucket"])
    key = f'{settings["replication_prefix"]}{uuid4().hex}.txt'

    with tempfile.TemporaryDirectory(prefix="s3-recovery-drill-") as directory:
        source_file = Path(directory) / "original.txt"
        recovery_file = Path(directory) / "recovered.txt"
        source_file.write_text(f"S3 recovery drill object {key}\n", encoding="utf-8")

        started = time.monotonic()
        upload = s3("put-object", *primary, key, "--body", str(source_file))
        source_version = upload["VersionId"]
        print(f"Key: {key}\nSource version: {source_version}", flush=True)

        def source_status():
            response = s3("head-object", *primary, key, "--version-id", source_version)
            if "ReplicationStatus" not in response:
                raise RuntimeError("No replication status for the source version. Check the rule and key prefix.")
            return response

        wait_for_replication(source_status, timeout, interval)
        replication_seconds = time.monotonic() - started

        reading = time.monotonic()
        replica = s3("head-object", *recovery, key)
        if replica.get("ReplicationStatus") != "REPLICA":
            raise RuntimeError("The recovery bucket returned an object without the REPLICA status.")
        recovery_version = replica["VersionId"]
        print(f"Recovery version: {recovery_version}", flush=True)
        s3("get-object", *recovery, key, "--version-id", recovery_version, str(recovery_file))
        if source_file.read_bytes() != recovery_file.read_bytes():
            raise RuntimeError("The recovered object's bytes differ from the original.")

    return {
        "key": key,
        "source_version": source_version,
        "recovery_version": recovery_version,
        "observed_replication_seconds": round(replication_seconds, 2),
        "recovery_read_seconds": round(time.monotonic() - reading, 2),
        "bytes_match": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=int, default=900, help="Seconds to wait for replication after upload")
    parser.add_argument("--interval", type=int, default=10, help="Seconds between replication status checks")
    args = parser.parse_args()
    if args.timeout <= 0 or args.interval <= 0:
        parser.error("--timeout and --interval must be positive")
    try:
        print(json.dumps(drill(terraform_outputs(), args.timeout, args.interval), indent=2))
    except subprocess.CalledProcessError as failure:
        print(failure.stderr.strip() or "An AWS CLI or Terraform command failed.", file=sys.stderr)
        return 1
    except (OSError, KeyError, ValueError, RuntimeError, subprocess.TimeoutExpired) as failure:
        print(f"Recovery drill failed: {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
