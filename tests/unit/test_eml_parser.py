"""Tests for EML ingestion / parsing."""

from pathlib import Path

import pytest

from qsr_ics.ingestion.eml_parser import parse_eml


def test_parse_eml_extracts_employee_name(sample_eml_path: Path) -> None:
    raw = parse_eml(sample_eml_path)
    assert raw.employee_full_name == "Jane Doe"


def test_parse_eml_extracts_location_header(sample_eml_path: Path) -> None:
    raw = parse_eml(sample_eml_path)
    assert "100 TestTown" in raw.location_header
    assert "02/16/26" in raw.location_header


def test_parse_eml_extracts_week_dates(sample_eml_path: Path) -> None:
    raw = parse_eml(sample_eml_path)
    assert raw.week_start_str == "02/16/26"
    assert raw.week_end_str == "02/22/26"


def test_parse_eml_extracts_total_hours(sample_eml_path: Path) -> None:
    raw = parse_eml(sample_eml_path)
    assert raw.total_hours_str == "32.00"


def test_parse_eml_extracts_seven_shifts(sample_eml_path: Path) -> None:
    raw = parse_eml(sample_eml_path)
    assert len(raw.shifts) == 7


def test_parse_eml_off_days(sample_eml_path: Path) -> None:
    raw = parse_eml(sample_eml_path)
    off_days = [s for s in raw.shifts if s.is_off]
    assert len(off_days) == 3
    off_names = {s.day_name for s in off_days}
    assert off_names == {"Tuesday", "Saturday", "Sunday"}


def test_parse_eml_working_day_has_role_and_time(sample_eml_path: Path) -> None:
    raw = parse_eml(sample_eml_path)
    monday = raw.shifts[0]
    assert monday.day_name == "Monday"
    assert not monday.is_off
    assert monday.role_line is not None
    assert "100" in monday.role_line
    assert monday.time_line is not None
    assert "AM" in monday.time_line


def test_parse_eml_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        parse_eml(tmp_path / "nonexistent.eml")


def test_parse_eml_empty_body(tmp_path: Path) -> None:
    eml = tmp_path / "empty.eml"
    eml.write_text(
        "MIME-Version: 1.0\nContent-Type: text/html\n\n<html><body></body></html>"
    )
    with pytest.raises(ValueError, match="Empty email body"):
        parse_eml(eml)
