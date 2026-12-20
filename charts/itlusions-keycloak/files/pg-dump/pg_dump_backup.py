"""Create a pg_dump backup, prune old dumps under a tiered retention policy,
and optionally push the new dump over scp."""

# AI generated code: GitHub Copilot Claude Haiku 5.5

import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class DailyRetentionPolicy:
    """Grandfather-father-son retention for the once-a-day tier: every dump
    is kept while within `daily_days`; past that, a Sunday's dump keeps
    living until `weekly_days`; past that, a 1st-of-the-month dump keeps
    living until `monthly_days`. Everything else past `daily_days` is
    pruned."""

    daily_days: int
    weekly_days: int
    monthly_days: int

    def keep(self, dump_date: datetime, age_days: float) -> bool:
        """Whether a dump this old, taken on this date, should survive.

        Args:
            dump_date: The calendar date (from the dump's own filename) the
                dump was taken on - not when this check runs.
            age_days: How many days old the dump is, as of now.

        Returns:
            True if the dump should be kept, False if it should be pruned.
        """
        if age_days <= self.daily_days:
            return True
        if dump_date.weekday() == 6 and age_days <= self.weekly_days:  # Sunday
            return True
        if dump_date.day == 1 and age_days <= self.monthly_days:
            return True
        return False


@dataclass(frozen=True)
class HourlyRetentionPolicy:
    """Flat, short-lived retention for the hourly tier: keep anything within
    `max_hours`, prune everything older. No day-of-week/month rules - this
    tier only exists to let a restore land within the last hour or two, not
    to be a long-term archive (that's what the daily tier is for)."""

    max_hours: int

    def keep(self, age_hours: float) -> bool:
        """Whether a dump this many hours old should survive."""
        return age_hours <= self.max_hours


@dataclass(frozen=True)
class BackupConfig:
    """Backup settings read from the CronJob environment."""

    database: str
    backup_dir: Path
    tier: str  # "daily" or "hourly" - picks both the filename and the retention rule
    daily_retention: DailyRetentionPolicy
    hourly_retention: HourlyRetentionPolicy
    remote_enabled: bool
    remote_user: str
    remote_host: str
    remote_path: str
    ssh_key: Path
    known_hosts: Path

    @classmethod
    def from_env(cls, env: dict[str, str]) -> "BackupConfig":
        """Build the configuration from environment variables.

        Args:
            env: Mapping of environment variable names to values.

        Returns:
            The parsed backup configuration.
        """
        tier = env.get("BACKUP_TIER", "daily")
        if tier not in ("daily", "hourly"):
            raise ValueError(f"BACKUP_TIER must be 'daily' or 'hourly', got {tier!r}")
        return cls(
            database=env["PGDATABASE"],
            backup_dir=Path(env.get("BACKUP_DIR", "/backup")),
            tier=tier,
            daily_retention=DailyRetentionPolicy(
                daily_days=int(env.get("RETENTION_DAILY_DAYS", "30")),
                weekly_days=int(env.get("RETENTION_WEEKLY_DAYS", "90")),
                monthly_days=int(env.get("RETENTION_MONTHLY_DAYS", "180")),
            ),
            hourly_retention=HourlyRetentionPolicy(
                max_hours=int(env.get("RETENTION_HOURLY_HOURS", "48")),
            ),
            remote_enabled=env.get("REMOTE_ENABLED", "false") == "true",
            remote_user=env.get("REMOTE_USER", ""),
            remote_host=env.get("REMOTE_HOST", ""),
            remote_path=env.get("REMOTE_PATH", ""),
            ssh_key=Path(env.get("SSH_KEY_PATH", "/ssh/id_ed25519")),
            known_hosts=Path(env.get("KNOWN_HOSTS_PATH", "/ssh/known_hosts")),
        )


class PgDumpBackup:
    """Run the dump, retention and remote push steps in order."""

    def __init__(self, config: BackupConfig) -> None:
        """Store the backup configuration.

        Args:
            config: Settings for this run.
        """
        self._config = config

    def run(self) -> None:
        """Create a dump, prune old dumps and push the new dump if remote is enabled."""
        dump_file = self.create_dump()
        self.prune_old_dumps()
        if self._config.remote_enabled:
            self.push_remote(dump_file)

    # The hourly tier gets its own filename segment so its prune pass only
    # ever touches its own files, and the daily/GFS tier's glob never picks
    # up hourly dumps (or vice versa). The daily tier keeps the original,
    # untagged filename shape so it doesn't orphan backups already on disk
    # from before this tier split existed - its glob pattern below requires
    # a digit right after the dash specifically so "-hourly-..." can't match.
    def _filename_prefix(self) -> str:
        return f"{self._config.database}-hourly-" if self._config.tier == "hourly" else f"{self._config.database}-"

    def _glob_pattern(self) -> str:
        if self._config.tier == "hourly":
            return f"{self._filename_prefix()}*.dump"
        return f"{self._config.database}-[0-9]*.dump"

    def create_dump(self) -> Path:
        """Write a custom-format dump atomically through a .partial file.

        Returns:
            Path to the finished dump file.
        """
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        final_file = self._config.backup_dir / f"{self._filename_prefix()}{timestamp}.dump"
        partial_file = final_file.with_name(final_file.name + ".partial")
        subprocess.run(
            ["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-f", str(partial_file)],
            check=True,
        )
        partial_file.rename(final_file)
        print(f"Dump written: {final_file}", flush=True)
        return final_file

    _NAME_PATTERN = re.compile(r"-(\d{8})-(\d{6})\.dump$")

    def prune_old_dumps(self) -> None:
        """Delete dumps this tier's retention rule no longer wants kept,
        based on the timestamp encoded in each dump's own filename."""
        now = datetime.now()
        for dump in self._config.backup_dir.glob(self._glob_pattern()):
            match = self._NAME_PATTERN.search(dump.name)
            if not match:
                continue  # not one of ours (or a stray .partial) - leave it alone
            dump_time = datetime.strptime(f"{match.group(1)}-{match.group(2)}", "%Y%m%d-%H%M%S")

            if self._config.tier == "hourly":
                age_hours = (now - dump_time).total_seconds() / 3600
                keep = self._config.hourly_retention.keep(age_hours)
                age_label = f"{age_hours:.1f}h"
            else:
                age_days = (now - dump_time).total_seconds() / 86400
                keep = self._config.daily_retention.keep(dump_time, age_days)
                age_label = f"{age_days:.1f}d"

            if not keep:
                dump.unlink()
                print(f"Removed (age {age_label}): {dump}", flush=True)

    def push_remote(self, dump_file: Path) -> None:
        """Copy the dump to the remote host with scp.

        Args:
            dump_file: Local dump file to copy.
        """
        destination = f"{self._config.remote_user}@{self._config.remote_host}:{self._config.remote_path}/"
        subprocess.run(
            [
                "scp",
                "-i",
                str(self._config.ssh_key),
                "-o",
                f"UserKnownHostsFile={self._config.known_hosts}",
                "-o",
                "StrictHostKeyChecking=yes",
                "-o",
                "BatchMode=yes",
                str(dump_file),
                destination,
            ],
            check=True,
        )
        print(f"Pushed to {self._config.remote_host}", flush=True)


if __name__ == "__main__":
    PgDumpBackup(BackupConfig.from_env(dict(os.environ))).run()
