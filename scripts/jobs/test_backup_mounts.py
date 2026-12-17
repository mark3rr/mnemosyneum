"""Offline tests for the Backup Manager's OMV disk checks (ADR-0079).

Run with python3 -B scripts/jobs/test_backup_mounts.py. Only standard library
modules are needed. All configuration, disks and transfers are simulated.
"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import backup_manager as backup
import sprache


DISK = Path("/srv/dev-disk-by-uuid-test")


class BackupMountTests(unittest.TestCase):
    def setUp(self):
        # Use the real per-job lock, log and status code in a private scratch
        # directory. No persistent configuration or service is required.
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.connection = {"type": "local", "base_path": str(self.root / "backup")}
        self.job = {
            "name": "test", "connection": "local", "direction": "push",
            "mode": "sync", "versioning": {"enabled": False}, "remote_path": "",
            "sources": [{"path": str(self.root), "label": "source"}],
        }
        config = patch.multiple(
            backup, REPO_ROOT=self.root, RUNTIME_DIR=self.root,
            LOCK_DIR=self.root / "locks", LOG_DIR=self.root / "logs",
            STATE_FILE=self.root / "state.json", _state_lock_path=self.root / "state.lock",
        )
        config.start()
        self.addCleanup(config.stop)
        self.stub(backup, "load_jobs", {"test": self.job})
        self.stub(backup, "load_connections", {"local": self.connection})
        self.stub(backup, "load_secret", {})
        self.stub(backup, "load_settings", {"pull_target_roots": [str(self.root)]})
        self.mounted = self.stub(os.path, "ismount", False)
        self.transfer = self.stub(backup, "_rclone", None)
        self.cleanup = self.stub(backup, "_prune_versions", None)
        self.addCleanup(sprache.setzen, sprache.aktuell())
        sprache.setzen("de")

    def stub(self, obj, name, value):
        mocked = patch.object(obj, name, return_value=value)
        self.addCleanup(mocked.stop)
        return mocked.start()

    def test_local_connection_missing_in_both_directions(self):
        self.connection["base_path"] = str(DISK / "private")
        for direction in ("pull", "push"):
            with self.subTest(direction=direction):
                self.job.update(direction=direction, local_target=str(self.root / "unused"))
                with self.assertRaisesRegex(backup.BackupError, "nicht eingebunden"):
                    backup._check_job_mounts(self.job)
                self.mounted.assert_called_with(DISK)

    def test_pull_destination_checked_before_creation(self):
        self.job.update(direction="pull", local_target=str(DISK / "new"))
        with self.assertRaises(backup.BackupError):
            backup._check_job_mounts(self.job)
        self.mounted.assert_called_once_with(DISK)

    def test_missing_later_source_records_failure_before_first_transfer(self):
        self.job["sources"].append({"path": str(DISK / "private"), "label": "other"})
        self.job["versioning"] = {"enabled": True, "keep_days": 30}
        backup.update_job_state("test", last_ok="earlier")
        self.assertFalse(backup.run_job("test"))
        self.transfer.assert_not_called()
        self.cleanup.assert_not_called()
        state = backup.load_state()["test"]
        self.assertEqual(state["status"], "failed")
        self.assertEqual(state["last_ok"], "earlier")
        self.assertIn("nicht eingebunden", state["error"])
        self.assertNotIn(str(DISK), state["error"])
        sprache.setzen("en")
        self.assertIn("not mounted", backup.overview()["jobs"][0]["state"]["error"])

    def test_restore_checks_backup_disk_before_creating_target(self):
        self.connection["base_path"] = str(DISK / "unavailable")
        target = self.root / "restore"
        with self.assertRaises(backup.BackupError):
            backup.restore("test", str(target))
        self.assertFalse(target.exists())
        self.transfer.assert_not_called()
        self.assertEqual(backup.load_state()["test"]["restore"]["status"], "failed")
        sprache.setzen("en")
        self.assertIn("not mounted", backup.read_log("test", "restore")["lines"][0])

    def test_restore_only_needs_backup_disk_and_destination(self):
        self.job["sources"] = [{"path": str(DISK / "lost"), "label": "source"}]
        backup._check_job_mounts(self.job, restore_target=self.root)
        self.mounted.assert_not_called()
        with self.assertRaises(backup.BackupError):
            backup._check_job_mounts(self.job, restore_target=DISK / "new")

    def test_remote_and_non_omv_paths_unaffected(self):
        self.connection.update(type="sftp", base_path=str(DISK / "remote"))
        self.job["sources"] = [{"preset": "git_bundle"}, {"path": "/mnt/source"}]
        backup._check_job_mounts(self.job)
        self.mounted.assert_not_called()

    def test_mounted_disk_allows_new_destination(self):
        self.mounted.return_value = True
        self.connection["base_path"] = str(DISK / "new")
        backup._check_job_mounts(self.job)
        self.mounted.assert_called_once_with(DISK)


if __name__ == "__main__":
    unittest.main()
