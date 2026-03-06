"""Tests for schedule validation."""

from datetime import date, time

import pytest

from qsr_ics.models import NormalizedSchedule, NormalizedShift
from qsr_ics.validation.validator import ValidationError, validate_schedule


def test_valid_schedule_passes(sample_normalized_schedule: NormalizedSchedule) -> None:
    result = validate_schedule(sample_normalized_schedule)
    assert result is sample_normalized_schedule


def test_empty_display_name(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad = NormalizedSchedule(
        employee_display_name="",
        employee_hash=sample_normalized_schedule.employee_hash,
        location_code=sample_normalized_schedule.location_code,
        building_nickname=sample_normalized_schedule.building_nickname,
        week_start=sample_normalized_schedule.week_start,
        week_end=sample_normalized_schedule.week_end,
        total_hours=sample_normalized_schedule.total_hours,
        shifts=list(sample_normalized_schedule.shifts),
    )
    with pytest.raises(ValidationError, match="employee_display_name"):
        validate_schedule(bad)


def test_empty_location_code(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad = NormalizedSchedule(
        employee_display_name=sample_normalized_schedule.employee_display_name,
        employee_hash=sample_normalized_schedule.employee_hash,
        location_code="",
        building_nickname=sample_normalized_schedule.building_nickname,
        week_start=sample_normalized_schedule.week_start,
        week_end=sample_normalized_schedule.week_end,
        total_hours=sample_normalized_schedule.total_hours,
        shifts=list(sample_normalized_schedule.shifts),
    )
    with pytest.raises(ValidationError, match="location_code"):
        validate_schedule(bad)


def test_empty_building_nickname(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad = NormalizedSchedule(
        employee_display_name=sample_normalized_schedule.employee_display_name,
        employee_hash=sample_normalized_schedule.employee_hash,
        location_code=sample_normalized_schedule.location_code,
        building_nickname="",
        week_start=sample_normalized_schedule.week_start,
        week_end=sample_normalized_schedule.week_end,
        total_hours=sample_normalized_schedule.total_hours,
        shifts=list(sample_normalized_schedule.shifts),
    )
    with pytest.raises(ValidationError, match="building_nickname"):
        validate_schedule(bad)


def test_week_end_not_sunday(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad = NormalizedSchedule(
        employee_display_name=sample_normalized_schedule.employee_display_name,
        employee_hash=sample_normalized_schedule.employee_hash,
        location_code=sample_normalized_schedule.location_code,
        building_nickname=sample_normalized_schedule.building_nickname,
        week_start=sample_normalized_schedule.week_start,
        week_end=date(2026, 2, 20),  # Friday
        total_hours=sample_normalized_schedule.total_hours,
        shifts=list(sample_normalized_schedule.shifts),
    )
    with pytest.raises(ValidationError, match="Sunday"):
        validate_schedule(bad)


def test_total_hours_negative(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad = NormalizedSchedule(
        employee_display_name=sample_normalized_schedule.employee_display_name,
        employee_hash=sample_normalized_schedule.employee_hash,
        location_code=sample_normalized_schedule.location_code,
        building_nickname=sample_normalized_schedule.building_nickname,
        week_start=sample_normalized_schedule.week_start,
        week_end=sample_normalized_schedule.week_end,
        total_hours=-1.0,
        shifts=list(sample_normalized_schedule.shifts),
    )
    with pytest.raises(ValidationError, match="total_hours"):
        validate_schedule(bad)


def test_bad_hash(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad = NormalizedSchedule(
        employee_display_name=sample_normalized_schedule.employee_display_name,
        employee_hash="tooshort",
        location_code=sample_normalized_schedule.location_code,
        building_nickname=sample_normalized_schedule.building_nickname,
        week_start=sample_normalized_schedule.week_start,
        week_end=sample_normalized_schedule.week_end,
        total_hours=sample_normalized_schedule.total_hours,
        shifts=list(sample_normalized_schedule.shifts),
    )
    with pytest.raises(ValidationError, match="employee_hash"):
        validate_schedule(bad)


def test_week_start_not_monday(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad = NormalizedSchedule(
        employee_display_name=sample_normalized_schedule.employee_display_name,
        employee_hash=sample_normalized_schedule.employee_hash,
        location_code=sample_normalized_schedule.location_code,
        building_nickname=sample_normalized_schedule.building_nickname,
        week_start=date(2026, 2, 17),  # Tuesday
        week_end=sample_normalized_schedule.week_end,
        total_hours=sample_normalized_schedule.total_hours,
        shifts=list(sample_normalized_schedule.shifts),
    )
    with pytest.raises(ValidationError, match="Monday"):
        validate_schedule(bad)


def test_wrong_shift_count(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad = NormalizedSchedule(
        employee_display_name=sample_normalized_schedule.employee_display_name,
        employee_hash=sample_normalized_schedule.employee_hash,
        location_code=sample_normalized_schedule.location_code,
        building_nickname=sample_normalized_schedule.building_nickname,
        week_start=sample_normalized_schedule.week_start,
        week_end=sample_normalized_schedule.week_end,
        total_hours=sample_normalized_schedule.total_hours,
        shifts=list(sample_normalized_schedule.shifts[:3]),
    )
    with pytest.raises(ValidationError, match="7 shifts"):
        validate_schedule(bad)


def test_shift_outside_week(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad_shifts = list(sample_normalized_schedule.shifts)
    bad_shifts[0] = NormalizedShift(
        shift_date=date(2026, 3, 1),  # outside week range
        day_name="Monday",
        role_code="100",
        role_name="Barista",
        shift_start=time(8, 0),
        shift_end=time(16, 0),
        is_off=False,
    )
    bad = NormalizedSchedule(
        employee_display_name=sample_normalized_schedule.employee_display_name,
        employee_hash=sample_normalized_schedule.employee_hash,
        location_code=sample_normalized_schedule.location_code,
        building_nickname=sample_normalized_schedule.building_nickname,
        week_start=sample_normalized_schedule.week_start,
        week_end=sample_normalized_schedule.week_end,
        total_hours=sample_normalized_schedule.total_hours,
        shifts=bad_shifts,
    )
    with pytest.raises(ValidationError, match="outside week"):
        validate_schedule(bad)


def test_non_off_missing_times(sample_normalized_schedule: NormalizedSchedule) -> None:
    bad_shifts = list(sample_normalized_schedule.shifts)
    bad_shifts[0] = NormalizedShift(
        shift_date=date(2026, 2, 16),
        day_name="Monday",
        role_code="100",
        role_name="Barista",
        shift_start=None,
        shift_end=None,
        is_off=False,
    )
    bad = NormalizedSchedule(
        employee_display_name=sample_normalized_schedule.employee_display_name,
        employee_hash=sample_normalized_schedule.employee_hash,
        location_code=sample_normalized_schedule.location_code,
        building_nickname=sample_normalized_schedule.building_nickname,
        week_start=sample_normalized_schedule.week_start,
        week_end=sample_normalized_schedule.week_end,
        total_hours=sample_normalized_schedule.total_hours,
        shifts=bad_shifts,
    )
    with pytest.raises(ValidationError, match="no start time"):
        validate_schedule(bad)
