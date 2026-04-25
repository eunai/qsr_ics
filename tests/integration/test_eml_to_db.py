"""Integration tests: full EML → DB pipeline and overwrite scenario."""

import sqlite3
from pathlib import Path

from qsr_ics.ingestion.eml_parser import parse_eml
from qsr_ics.normalization.normalizer import normalize_schedule
from qsr_ics.persistence.repository import ScheduleRepository
from qsr_ics.validation.validator import validate_schedule


def _run_pipeline(eml_path: Path, conn: sqlite3.Connection) -> int:
    """Run the full ingestion pipeline and return the work_week id."""
    raw = parse_eml(eml_path)
    normalized = normalize_schedule(raw)
    validated = validate_schedule(normalized)
    repo = ScheduleRepository(conn)
    ww_id, _, _, _ = repo.save_work_week(validated)
    return ww_id


def test_eml_to_db_pipeline(sample_eml_path: Path, in_memory_db: sqlite3.Connection) -> None:
    """Parse fixture EML, normalize, validate, persist; verify DB contents."""
    ww_id = _run_pipeline(sample_eml_path, in_memory_db)

    repo = ScheduleRepository(in_memory_db)
    employees = repo.list_employees()
    assert len(employees) == 1
    assert employees[0][1] == "Jane D"

    weeks = repo.get_work_weeks_for_employee(employees[0][0])
    assert len(weeks) == 1
    assert weeks[0][3] == 32.0

    shifts = repo.get_shifts_for_work_week(ww_id)
    assert len(shifts) == 7
    off_shifts = [s for s in shifts if s[7] == 1]
    assert len(off_shifts) == 3


def test_overwrite_identical_skips_write(
    sample_eml_path: Path, in_memory_db: sqlite3.Connection
) -> None:
    """Ingesting the same EML twice leaves one work_week unchanged (no rewrite)."""
    ww_id1 = _run_pipeline(sample_eml_path, in_memory_db)
    ww_id2 = _run_pipeline(sample_eml_path, in_memory_db)

    assert ww_id2 == ww_id1

    repo = ScheduleRepository(in_memory_db)
    shifts = repo.get_shifts_for_work_week(ww_id1)
    assert len(shifts) == 7

    cur = in_memory_db.execute("SELECT COUNT(*) FROM work_weeks")
    assert cur.fetchone()[0] == 1

    cur = in_memory_db.execute("SELECT COUNT(*) FROM shifts")
    assert cur.fetchone()[0] == 7


def test_check_existing_schedule_matches_saved_week(
    sample_eml_path: Path, in_memory_db: sqlite3.Connection
) -> None:
    """After one save, check_existing_schedule reports identical for the same parsed week."""
    raw = parse_eml(sample_eml_path)
    normalized = normalize_schedule(raw)
    validated = validate_schedule(normalized)
    repo = ScheduleRepository(in_memory_db)
    repo.save_work_week(validated)
    exists, identical, ts = repo.check_existing_schedule(validated)
    assert exists is True
    assert identical is True
    assert ts is not None


def test_pipeline_creates_employee_and_location(
    sample_eml_path: Path, in_memory_db: sqlite3.Connection
) -> None:
    """Pipeline creates employee and location records."""
    _run_pipeline(sample_eml_path, in_memory_db)

    cur = in_memory_db.execute("SELECT employee_display_name FROM employees")
    assert cur.fetchone()[0] == "Jane D"

    cur = in_memory_db.execute("SELECT location_code, building_nickname FROM locations")
    row = cur.fetchone()
    assert row[0] == "100"
    assert row[1] == "TestTown"
