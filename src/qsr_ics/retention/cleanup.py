"""Retention cleanup routines (Retention_Cleanup module)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from qsr_ics.persistence import ScheduleRepository, init_db


def clean_schedule_retention(database_path: Path, retention_days_schedule: int) -> int:
    """Delete old work weeks while preserving current active schedules."""
    now = datetime.now(UTC)
    cutoff_date = now.date() - timedelta(days=retention_days_schedule)
    today_iso = now.date().isoformat()

    conn = init_db(str(database_path))
    try:
        repo = ScheduleRepository(conn)
        return repo.delete_work_weeks_older_than(cutoff_date.isoformat(), today_iso)
    finally:
        conn.close()


def clean_log_retention(log_dir: Path, retention_days_logs: int) -> int:
    """Delete old JSONL log files by file modification time."""
    if not log_dir.exists():
        return 0

    cutoff = datetime.now(UTC) - timedelta(days=retention_days_logs)
    removed = 0
    for file_path in log_dir.glob("*.jsonl"):
        modified = datetime.fromtimestamp(file_path.stat().st_mtime, tz=UTC)
        if modified < cutoff:
            file_path.unlink(missing_ok=True)
            removed += 1
    return removed
