import io
from contextlib import redirect_stdout
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from scripts import recovery_drill


class RecoveryDrillTest(unittest.TestCase):
    def test_waits_until_replication_completes(self):
        read_status = Mock(side_effect=[
            {"ReplicationStatus": "PENDING"},
            {"ReplicationStatus": "COMPLETED"},
        ])
        with patch.object(recovery_drill.time, "sleep") as sleep:
            recovery_drill.wait_for_replication(read_status, timeout=30, interval=1)
        self.assertEqual(read_status.call_count, 2)
        sleep.assert_called_once_with(1)

    def test_replication_failure_stops_the_drill(self):
        read_status = Mock(return_value={"ReplicationStatus": "FAILED"})
        with self.assertRaisesRegex(RuntimeError, "reported replication failure"):
            recovery_drill.wait_for_replication(read_status, timeout=30, interval=1)

    def test_replication_timeout_is_bounded(self):
        read_status = Mock(return_value={"ReplicationStatus": "PENDING"})
        with patch.object(recovery_drill.time, "monotonic", side_effect=[0, 10]):
            with self.assertRaises(TimeoutError):
                recovery_drill.wait_for_replication(read_status, timeout=10, interval=1)

    def test_recovery_read_uses_the_replica_and_compares_bytes(self):
        settings = {
            "primary_region": "us-east-1",
            "recovery_region": "us-west-2",
            "account_id": "123456789012",
            "primary_bucket": "lab-primary",
            "recovery_bucket": "lab-recovery",
            "replication_prefix": "recovery-drill/",
        }
        original = None

        def fake_s3(operation, region, account, bucket, key, *arguments):
            nonlocal original
            self.assertEqual(account, settings["account_id"])
            self.assertTrue(key.startswith("recovery-drill/"))
            self.assertEqual(bucket, "lab-primary" if region == "us-east-1" else "lab-recovery")
            if operation == "put-object":
                original = Path(arguments[-1]).read_bytes()
                return {"VersionId": "source-version"}
            if operation == "head-object" and bucket == "lab-primary":
                self.assertEqual(arguments, ("--version-id", "source-version"))
                return {"ReplicationStatus": "COMPLETED"}
            if operation == "head-object":
                return {"ReplicationStatus": "REPLICA", "VersionId": "replica-version"}
            self.assertEqual(operation, "get-object")
            self.assertEqual(arguments[:2], ("--version-id", "replica-version"))
            Path(arguments[-1]).write_bytes(original)
            return {}

        with patch.object(recovery_drill, "s3", side_effect=fake_s3), redirect_stdout(io.StringIO()):
            result = recovery_drill.drill(settings, timeout=30, interval=1)
        self.assertTrue(result["bytes_match"])
        self.assertEqual(result["recovery_version"], "replica-version")


if __name__ == "__main__":
    unittest.main()
