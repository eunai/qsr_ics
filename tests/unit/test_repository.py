"""Tests for the ScheduleRepository (persistence layer)."""

import sqlite3

from qsr_ics.models import NormalizedSchedule
from qsr_ics.persistence.repository import ScheduleRepository


def test_upsert_employee_creates(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    eid = repo.upsert_employee("Jane D", "a" * 64)
    assert eid >= 1
    rows = repo.list_employees()
    assert len(rows) == 1
    assert rows[0][1] == "Jane D"


def test_upsert_employee_updates_name(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    eid1 = repo.upsert_employee("Jane D", "a" * 64)
    eid2 = repo.upsert_employee("Jane Doe", "a" * 64)
    assert eid1 == eid2
    rows = repo.list_employees()
    assert len(rows) == 1
    assert rows[0][1] == "Jane Doe"


def test_upsert_location_creates(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    lid = repo.upsert_location("100", "TestTown")
    assert lid >= 1


def test_upsert_location_deduplicates(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    lid1 = repo.upsert_location("100", "TestTown")
    lid2 = repo.upsert_location("100", "TestTown")
    assert lid1 == lid2


def test_save_work_week(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    ww_id = repo.save_work_week(sample_normalized_schedule)
    assert ww_id >= 1

    shifts = repo.get_shifts_for_work_week(ww_id)
    assert len(shifts) == 7


def test_overwrite_policy(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    ww_id1 = repo.save_work_week(sample_normalized_schedule)
    shifts1 = repo.get_shifts_for_work_week(ww_id1)
    assert len(shifts1) == 7

    ww_id2 = repo.save_work_week(sample_normalized_schedule)
    assert ww_id2 != ww_id1

    old_shifts = repo.get_shifts_for_work_week(ww_id1)
    assert len(old_shifts) == 0

    new_shifts = repo.get_shifts_for_work_week(ww_id2)
    assert len(new_shifts) == 7

    cur = in_memory_db.execute("SELECT COUNT(*) FROM work_weeks")
    assert cur.fetchone()[0] == 1


def test_list_employees(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    repo.save_work_week(sample_normalized_schedule)
    employees = repo.list_employees()
    assert len(employees) == 1
    assert employees[0][1] == sample_normalized_schedule.employee_display_name


def test_get_work_weeks_for_employee(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    repo.save_work_week(sample_normalized_schedule)
    employees = repo.list_employees()
    emp_id = employees[0][0]
    weeks = repo.get_work_weeks_for_employee(emp_id)
    assert len(weeks) == 1
    assert weeks[0][3] == 32.0
