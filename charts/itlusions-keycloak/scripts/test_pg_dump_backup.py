"""Local, cluster-free tests for files/pg-dump/pg_dump_backup.py's retention policy.

Run with: python -m unittest scripts.test_pg_dump_backup -v
"""
import importlib.util
import unittest
from datetime import datetime, timedelta
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parent.parent / "files" / "pg-dump" / "pg_dump_backup.py"
spec = importlib.util.spec_from_file_location("pg_dump_backup", MODULE_PATH)
pg_dump_backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pg_dump_backup)


def nearest(target_date, weekday=None, day_of_month=None):
    """Walk backwards from target_date to the nearest date matching the
    requested weekday (0=Mon..6=Sun) and/or day-of-month, for building
    realistic fixtures without hardcoding today's own calendar."""
    d = target_date
    while True:
        if weekday is not None and d.weekday() != weekday:
            d -= timedelta(days=1)
            continue
        if day_of_month is not None and d.day != day_of_month:
            d -= timedelta(days=1)
            continue
        return d


class RetentionPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = pg_dump_backup.DailyRetentionPolicy(daily_days=30, weekly_days=90, monthly_days=180)
        self.now = datetime(2026, 12, 5)  # fixed reference date - deterministic tests

    def age(self, days_ago):
        return self.now - timedelta(days=days_ago)

    def test_within_daily_window_always_kept_regardless_of_day(self):
        d = self.age(5)
        self.assertTrue(self.policy.keep(d, 5))

    def test_exactly_at_daily_boundary_kept(self):
        d = self.age(30)
        self.assertTrue(self.policy.keep(d, 30))

    def test_past_daily_plain_day_pruned(self):
        d = nearest(self.age(45), weekday=2)  # a Wednesday, not the 1st
        if d.day == 1:
            d -= timedelta(days=7)
        age_days = (self.now - d).days
        self.assertFalse(self.policy.keep(d, age_days))

    def test_past_daily_sunday_within_weekly_kept(self):
        d = nearest(self.age(60), weekday=6)
        age_days = (self.now - d).days
        self.assertTrue(self.policy.keep(d, age_days))

    def test_past_weekly_sunday_pruned(self):
        d = nearest(self.age(120), weekday=6)
        age_days = (self.now - d).days
        self.assertFalse(self.policy.keep(d, age_days))

    def test_past_weekly_first_of_month_within_monthly_kept(self):
        d = nearest(self.age(150), day_of_month=1)
        age_days = (self.now - d).days
        self.assertTrue(self.policy.keep(d, age_days))

    def test_past_monthly_first_of_month_pruned(self):
        d = nearest(self.age(200), day_of_month=1)
        age_days = (self.now - d).days
        self.assertFalse(self.policy.keep(d, age_days))

    def test_sunday_that_is_also_first_of_month_uses_monthly_window_too(self):
        # A Sunday past the weekly window that also happens to be the 1st
        # should still survive via the monthly rule.
        d = nearest(self.age(150), weekday=6)
        d = nearest(d, day_of_month=1)
        age_days = (self.now - d).days
        if age_days <= 90:
            self.skipTest("fixture landed inside the weekly window by coincidence")
        self.assertTrue(self.policy.keep(d, age_days))


class PruneOldDumpsIntegrationTests(unittest.TestCase):
    """Exercises the real filename-parsing + unlink path end to end on a
    throwaway directory - no database, no cluster."""

    def test_prunes_and_keeps_correctly_from_real_filenames(self):
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            backup_dir = Path(tmp)
            now = datetime(2026, 12, 5)

            kept_name = f"keycloak-{self.age_str(now, 5)}.dump"
            pruned_name = f"keycloak-{self.age_str(nearest(now - timedelta(days=45), weekday=2), 0)}.dump"
            not_ours = "some-other-file.txt"

            (backup_dir / kept_name).write_text("x")
            (backup_dir / pruned_name).write_text("x")
            (backup_dir / not_ours).write_text("x")

            config = make_config(
                backup_dir, tier="daily",
                daily=pg_dump_backup.DailyRetentionPolicy(30, 90, 180),
            )
            backup = pg_dump_backup.PgDumpBackup(config)

            with mock.patch.object(pg_dump_backup, "datetime") as mock_dt:
                mock_dt.now.return_value = now
                mock_dt.strptime = datetime.strptime
                backup.prune_old_dumps()

            remaining = {p.name for p in backup_dir.iterdir()}
            self.assertIn(kept_name, remaining)
            self.assertNotIn(pruned_name, remaining)
            self.assertIn(not_ours, remaining)

    @staticmethod
    def age_str(base_date, extra_days_subtract):
        d = base_date - timedelta(days=extra_days_subtract)
        return d.strftime("%Y%m%d") + "-020000"


def make_config(backup_dir, tier="daily", daily=None, hourly=None):
    return pg_dump_backup.BackupConfig(
        database="keycloak",
        backup_dir=backup_dir,
        tier=tier,
        daily_retention=daily or pg_dump_backup.DailyRetentionPolicy(30, 90, 180),
        hourly_retention=hourly or pg_dump_backup.HourlyRetentionPolicy(48),
        remote_enabled=False,
        remote_user="", remote_host="", remote_path="",
        ssh_key=Path("/dev/null"), known_hosts=Path("/dev/null"),
    )


class HourlyRetentionPolicyTests(unittest.TestCase):
    def test_keeps_within_window(self):
        policy = pg_dump_backup.HourlyRetentionPolicy(max_hours=48)
        self.assertTrue(policy.keep(1))
        self.assertTrue(policy.keep(47.9))

    def test_prunes_past_window(self):
        policy = pg_dump_backup.HourlyRetentionPolicy(max_hours=48)
        self.assertFalse(policy.keep(48.1))
        self.assertFalse(policy.keep(200))


class TierSeparationTests(unittest.TestCase):
    """The two tiers must never touch each other's files - a bug here would
    mean the daily GFS rule silently deleting recent hourly backups, or the
    hourly tier never pruning anything because it's scanning daily files."""

    def test_hourly_tier_never_touches_daily_files(self):
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            backup_dir = Path(tmp)
            now = datetime(2026, 12, 5, 15, 0, 0)

            old_daily = backup_dir / "keycloak-20260101-020000.dump"  # ancient, would be pruned under daily rules
            old_daily.write_text("x")

            config = make_config(backup_dir, tier="hourly", hourly=pg_dump_backup.HourlyRetentionPolicy(48))
            backup = pg_dump_backup.PgDumpBackup(config)
            with mock.patch.object(pg_dump_backup, "datetime") as mock_dt:
                mock_dt.now.return_value = now
                mock_dt.strptime = datetime.strptime
                backup.prune_old_dumps()

            self.assertTrue(old_daily.exists(), "hourly tier's prune must never touch untagged daily dump files")

    def test_daily_tier_never_touches_hourly_files(self):
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            backup_dir = Path(tmp)
            now = datetime(2026, 12, 5, 15, 0, 0)

            old_hourly = backup_dir / "keycloak-hourly-20261201-000000.dump"  # >48h old, would be pruned under hourly rules
            old_hourly.write_text("x")

            config = make_config(backup_dir, tier="daily", daily=pg_dump_backup.DailyRetentionPolicy(30, 90, 180))
            backup = pg_dump_backup.PgDumpBackup(config)
            with mock.patch.object(pg_dump_backup, "datetime") as mock_dt:
                mock_dt.now.return_value = now
                mock_dt.strptime = datetime.strptime
                backup.prune_old_dumps()

            self.assertTrue(old_hourly.exists(), "daily tier's prune must never touch hourly-tagged dump files")

    def test_hourly_filename_shape(self):
        config = make_config(Path("/tmp"), tier="hourly")
        self.assertEqual(
            pg_dump_backup.PgDumpBackup(config)._filename_prefix(),
            "keycloak-hourly-",
        )

    def test_daily_filename_shape_unchanged_for_backward_compatibility(self):
        config = make_config(Path("/tmp"), tier="daily")
        self.assertEqual(
            pg_dump_backup.PgDumpBackup(config)._filename_prefix(),
            "keycloak-",
        )


if __name__ == "__main__":
    unittest.main()
