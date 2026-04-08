"""Unit tests for retention cleanup module (Retention_Cleanup module)."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

from qsr_ics.models import NormalizedSchedule
from qsr_ics.persistence.repository import ScheduleRepository
from qsr_ics.persistence.schema import init_db
from qsr_ics.retention import clean_log_retention, clean_schedule_retention


def _open_repo(db_path: Path) -> tuple[sqlite3.Connection, ScheduleRepository]:
    conn = init_db(str(db_path))
    return conn, ScheduleRepository(conn)


def test_clean_schedule_retention_removes_old_weeks(
    sample_normalized_schedule: NormalizedSchedule, tmp_path: Path
) -> None:
    db_path = tmp_path / "retention_test.db"
    conn, repo = _open_repo(db_path)
    try:
        old_schedule = replace(
            sample_normalized_schedule,
            week_start=date(2020, 1, 6),
            week_end=date(2020, 1, 12),
        )
        today = datetime.now().date()
        recent_schedule = replace(
            sample_normalized_schedule,
            week_start=today - timedelta(days=2),
            week_end=today + timedelta(days=4),
        )

        repo.save_work_week(old_schedule)
        repo.save_work_week(recent_schedule)

        removed = clean_schedule_retention(db_path, retention_days_schedule=90)
        assert removed == 1

        cur = conn.execute("SELECT COUNT(*) FROM work_weeks")
        assert cur.fetchone()[0] == 1

        cur = conn.execute("SELECT week_end FROM work_weeks")
        assert cur.fetchone()[0] == recent_schedule.week_end.isoformat()
    finally:
        conn.close()


def test_clean_log_retention_removes_only_old_jsonl(tmp_path: Path) -> None:
    old_file = tmp_path / "old.jsonl"
    recent_file = tmp_path / "recent.jsonl"
    other_file = tmp_path / "notes.txt"
    old_file.write_text("{}", encoding="utf-8")
    recent_file.write_text("{}", encoding="utf-8")
    other_file.write_text("keep", encoding="utf-8")

    old_time = (datetime.now() - timedelta(days=31)).timestamp()
    os.utime(old_file, (old_time, old_time))

    removed = clean_log_retention(tmp_path, retention_days_logs=30)
    assert removed == 1
    assert not old_file.exists()
    assert recent_file.exists()
    assert other_file.exists()
