"""Tests for normalization: names, hashes, dates, times, roles."""

import hashlib
from datetime import date, time

import pytest

from qsr_ics.models import RawSchedule
from qsr_ics.normalization.normalizer import (
    build_display_name,
    build_employee_hash,
    normalize_schedule,
    parse_date_mm_dd,
    parse_date_mm_dd_yy,
    parse_location,
    parse_role,
    parse_time,
    parse_time_range,
)


class TestBuildEmployeeHash:
    def test_basic(self) -> None:
        h = build_employee_hash("Jane Doe")
        assert h == hashlib.sha256(b"jane doe").hexdigest()

    def test_strips_whitespace(self) -> None:
        assert build_employee_hash("  Jane Doe  ") == build_employee_hash("Jane Doe")

    def test_case_insensitive(self) -> None:
        assert build_employee_hash("JANE DOE") == build_employee_hash("jane doe")

    def test_length_64(self) -> None:
        assert len(build_employee_hash("Any Name")) == 64


class TestBuildDisplayName:
    def test_two_parts(self) -> None:
        assert build_display_name("Jane Doe") == "Jane D"

    def test_three_parts(self) -> None:
        assert build_display_name("Mary Jane Watson") == "Mary W"

    def test_single_name(self) -> None:
        assert build_display_name("Madonna") == "Madonna"

    def test_strips_whitespace(self) -> None:
        assert build_display_name("  Jane  Doe  ") == "Jane D"


class TestParseDateMmDdYy:
    def test_basic(self) -> None:
        assert parse_date_mm_dd_yy("02/16/26") == date(2026, 2, 16)

    def test_end_of_year(self) -> None:
        assert parse_date_mm_dd_yy("12/31/25") == date(2025, 12, 31)


class TestParseDateMmDd:
    def test_basic(self) -> None:
        assert parse_date_mm_dd("03/02", 2026) == date(2026, 3, 2)


class TestParseTime:
    def test_am(self) -> None:
        assert parse_time("08:00 AM") == time(8, 0)

    def test_pm(self) -> None:
        assert parse_time("01:30 PM") == time(13, 30)

    def test_noon(self) -> None:
        assert parse_time("12:00 PM") == time(12, 0)


class TestParseLocation:
    def test_basic(self) -> None:
        header = "100 TestTown - TestTown Schedule for work week 02/16/26 to 02/22/26:"
        code, nickname = parse_location(header)
        assert code == "100"
        assert nickname == "TestTown"

    def test_multi_word(self) -> None:
        header = "333 Alameda - Alameda Schedule for work week 03/02/26 to 03/08/26:"
        code, nickname = parse_location(header)
        assert code == "333"
        assert nickname == "Alameda"

    def test_invalid_raises(self) -> None:
        with pytest.raises(ValueError):
            parse_location("Not a valid header")


class TestParseRole:
    def test_basic(self) -> None:
        code, name = parse_role("100 Hourly  Barista")
        assert code == "100"
        assert name == "Hourly Barista"

    def test_shift_supervisor(self) -> None:
        code, name = parse_role("200 Shift Supervisor")
        assert code == "200"
        assert name == "Shift Supervisor"

    def test_invalid_raises(self) -> None:
        with pytest.raises(ValueError):
            parse_role("NoCodeHere")


class TestParseTimeRange:
    def test_basic(self) -> None:
        start, end = parse_time_range("08:00 AM-04:00 PM")
        assert start == time(8, 0)
        assert end == time(16, 0)

    def test_with_spaces(self) -> None:
        start, end = parse_time_range("06:15 AM - 01:00 PM")
        assert start == time(6, 15)
        assert end == time(13, 0)


class TestNormalizeSchedule:
    def test_basic(self, sample_raw_schedule: RawSchedule) -> None:
        result = normalize_schedule(sample_raw_schedule)
        assert result.employee_display_name == "Jane D"
        assert len(result.employee_hash) == 64
        assert result.location_code == "100"
        assert result.building_nickname == "TestTown"
        assert result.week_start == date(2026, 2, 16)
        assert result.week_end == date(2026, 2, 22)
        assert result.total_hours == 32.0
        assert len(result.shifts) == 7

    def test_off_shifts(self, sample_raw_schedule: RawSchedule) -> None:
        result = normalize_schedule(sample_raw_schedule)
        off = [s for s in result.shifts if s.is_off]
        assert len(off) == 3

    def test_working_shift_times(self, sample_raw_schedule: RawSchedule) -> None:
        result = normalize_schedule(sample_raw_schedule)
        monday = result.shifts[0]
        assert not monday.is_off
        assert monday.shift_start == time(8, 0)
        assert monday.shift_end == time(16, 0)
        assert monday.role_code == "100"
        assert monday.role_name == "Hourly Barista"
