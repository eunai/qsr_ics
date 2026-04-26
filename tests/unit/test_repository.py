"""Tests for the ScheduleRepository (persistence layer)."""

import sqlite3
from dataclasses import replace

from qsr_ics.models import NormalizedSchedule
from qsr_ics.persistence.repository import ScheduleRepository


def test_ingested_content_hash_round_trip(in_memory_db: sqlite3.Connection) -> None:
    """Ingested .eml byte hashes (no paths) for Inbox scan dedupe."""
    repo = ScheduleRepository(in_memory_db)
    h = "a" * 64
    assert not repo.has_ingested_content_hash(h)
    repo.record_ingested_content_hash(h, "ok")
    assert repo.has_ingested_content_hash(h)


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


def test_set_and_get_employee_alias_by_hash(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    repo.upsert_employee("Jane D", "a" * 64)
    assert repo.get_employee_alias_by_hash("a" * 64) is None

    repo.set_employee_alias_by_hash("a" * 64, "jane")
    assert repo.get_employee_alias_by_hash("a" * 64) == "jane"

    repo.set_employee_alias_by_hash("a" * 64, None)
    assert repo.get_employee_alias_by_hash("a" * 64) is None


def test_get_employee_alias_by_hash_not_found(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    assert repo.get_employee_alias_by_hash("b" * 64) is None


def test_upsert_location_creates(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    lid = repo.upsert_location("100", "TestTown")
    assert lid >= 1


def test_upsert_location_deduplicates(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    lid1 = repo.upsert_location("100", "TestTown")
    lid2 = repo.upsert_location("100", "TestTown")
    assert lid1 == lid2


def test_check_existing_schedule_no_row(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    """No employee/week persisted yet."""
    repo = ScheduleRepository(in_memory_db)
    assert repo.check_existing_schedule(sample_normalized_schedule) == (False, False, None)


def test_check_existing_schedule_identical(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    repo.save_work_week(sample_normalized_schedule)
    exists, identical, ts = repo.check_existing_schedule(sample_normalized_schedule)
    assert exists is True
    assert identical is True
    assert ts is not None


def test_check_existing_schedule_different(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    from datetime import time

    repo = ScheduleRepository(in_memory_db)
    repo.save_work_week(sample_normalized_schedule)
    modified_shifts = list(sample_normalized_schedule.shifts)
    modified_shifts[0] = replace(
        modified_shifts[0],
        shift_start=time(10, 0),
        shift_end=time(18, 0),
    )
    modified = replace(sample_normalized_schedule, shifts=modified_shifts)
    exists, identical, ts = repo.check_existing_schedule(modified)
    assert exists is True
    assert identical is False
    assert ts is not None


def test_save_work_week(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    ww_id, was_updated, changed, skipped = repo.save_work_week(sample_normalized_schedule)
    assert ww_id >= 1
    assert was_updated is False
    assert changed == []
    assert skipped is False

    shifts = repo.get_shifts_for_work_week(ww_id)
    assert len(shifts) == 7


def test_overwrite_identical_week_skips_write(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    """Saving the same schedule again returns same id and does not rewrite."""
    repo = ScheduleRepository(in_memory_db)
    ww_id1, _, _, _ = repo.save_work_week(sample_normalized_schedule)
    shifts1 = repo.get_shifts_for_work_week(ww_id1)
    assert len(shifts1) == 7

    ww_id2, was_updated, changed, skipped = repo.save_work_week(sample_normalized_schedule)
    assert ww_id2 == ww_id1
    assert was_updated is False
    assert changed == []
    assert skipped is True

    shifts2 = repo.get_shifts_for_work_week(ww_id2)
    assert len(shifts2) == 7
    cur = in_memory_db.execute("SELECT COUNT(*) FROM work_weeks")
    assert cur.fetchone()[0] == 1


def test_overwrite_policy_when_different(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    """Overwriting with different shifts replaces week and returns updated + changed indices."""
    from datetime import time

    repo = ScheduleRepository(in_memory_db)
    ww_id1, _, _, _ = repo.save_work_week(sample_normalized_schedule)
    shifts1 = repo.get_shifts_for_work_week(ww_id1)
    assert len(shifts1) == 7

    # Change one shift (e.g. different start time)
    modified_shifts = list(sample_normalized_schedule.shifts)
    modified_shifts[0] = replace(
        modified_shifts[0],
        shift_start=time(10, 0),
        shift_end=time(18, 0),
    )
    modified_schedule = replace(
        sample_normalized_schedule,
        shifts=modified_shifts,
    )
    ww_id2, was_updated, changed, skipped = repo.save_work_week(modified_schedule)
    assert ww_id2 != ww_id1
    assert was_updated is True
    assert skipped is False
    assert 0 in changed
    assert len(repo.get_shifts_for_work_week(ww_id2)) == 7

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


def test_can_offer_export_requires_employee_and_schedule(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    assert repo.can_offer_export() is False


def test_export_queries_return_week_and_shift_data(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    ww_id, _, _, _ = repo.save_work_week(sample_normalized_schedule)

    assert repo.can_offer_export() is True
    week = repo.get_export_work_week(ww_id)
    assert week is not None
    assert week[0] == "Jane D"
    assert week[3] == "100"
    assert week[7] is None  # location alias defaults to None
    assert week[8] is None  # full_address defaults to None

    shifts = repo.get_export_shifts_for_work_week(ww_id)
    assert len(shifts) == 7


def test_set_location_alias(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    loc_id = repo.upsert_location("333", "Alameda")

    repo.set_location_alias(loc_id, "Work @ Little Tokyo")
    locations = repo.list_locations()
    assert len(locations) == 1
    assert locations[0][3] == "Work @ Little Tokyo"


def test_set_location_alias_clear(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    loc_id = repo.upsert_location("333", "Alameda")
    repo.set_location_alias(loc_id, "Work @ Little Tokyo")
    repo.set_location_alias(loc_id, None)

    locations = repo.list_locations()
    assert locations[0][3] is None


def test_list_locations(in_memory_db: sqlite3.Connection) -> None:
    repo = ScheduleRepository(in_memory_db)
    repo.upsert_location("100", "TestTown")
    repo.upsert_location("333", "Alameda")

    locations = repo.list_locations()
    assert len(locations) == 2
    assert locations[0][1] == "100"
    assert locations[1][1] == "333"


def test_export_work_week_includes_alias(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    ww_id, _, _, _ = repo.save_work_week(sample_normalized_schedule)

    locations = repo.list_locations()
    loc_id = locations[0][0]
    repo.set_location_alias(loc_id, "Work @ Little Tokyo")

    week = repo.get_export_work_week(ww_id)
    assert week is not None
    assert week[7] == "Work @ Little Tokyo"
    assert week[8] is None


def test_set_location_full_address(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    repo.upsert_location("333", "Alameda")
    repo.set_location_full_address("333", "Alameda", "123 Main St\nLos Angeles, CA 90001")

    ww_id, _, _, _ = repo.save_work_week(
        NormalizedSchedule(
            employee_display_name="Jane D",
            employee_hash="a" * 64,
            location_code="333",
            building_nickname="Alameda",
            week_start=sample_normalized_schedule.week_start,
            week_end=sample_normalized_schedule.week_end,
            total_hours=32.0,
            shifts=sample_normalized_schedule.shifts,
        )
    )
    week_meta = repo.get_export_work_week(ww_id)
    assert week_meta is not None
    assert week_meta[8] == "123 Main St\nLos Angeles, CA 90001"


def test_get_export_work_week_returns_full_address(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    ww_id, _, _, _ = repo.save_work_week(sample_normalized_schedule)
    repo.set_location_full_address(
        sample_normalized_schedule.location_code,
        sample_normalized_schedule.building_nickname,
        "The Coffee Bean\n333 S Alameda St\nLos Angeles, CA 90013",
    )

    week = repo.get_export_work_week(ww_id)
    assert week is not None
    assert week[8] == "The Coffee Bean\n333 S Alameda St\nLos Angeles, CA 90013"


def test_list_employees_with_alias(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    repo.save_work_week(sample_normalized_schedule)
    repo.set_employee_alias_by_hash(sample_normalized_schedule.employee_hash, "jane")

    rows = repo.list_employees_with_alias()
    assert len(rows) == 1
    assert rows[0][0] >= 1
    assert rows[0][1] == sample_normalized_schedule.employee_display_name
    assert rows[0][2] == "jane"


def test_delete_location_cascades(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    repo.save_work_week(sample_normalized_schedule)
    locations = repo.list_locations()
    loc_id = locations[0][0]

    repo.delete_location(loc_id)

    assert repo.list_locations() == []
    cur = in_memory_db.execute("SELECT COUNT(*) FROM work_weeks")
    assert cur.fetchone()[0] == 0
    cur = in_memory_db.execute("SELECT COUNT(*) FROM shifts")
    assert cur.fetchone()[0] == 0


def test_delete_employee_cascades(
    in_memory_db: sqlite3.Connection, sample_normalized_schedule: NormalizedSchedule
) -> None:
    repo = ScheduleRepository(in_memory_db)
    repo.save_work_week(sample_normalized_schedule)
    employees = repo.list_employees()
    emp_id = employees[0][0]

    repo.delete_employee(emp_id)

    assert repo.list_employees() == []
    cur = in_memory_db.execute("SELECT COUNT(*) FROM work_weeks")
    assert cur.fetchone()[0] == 0
    cur = in_memory_db.execute("SELECT COUNT(*) FROM shifts")
    assert cur.fetchone()[0] == 0
