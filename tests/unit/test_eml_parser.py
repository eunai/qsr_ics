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


def test_parse_eml_forwarded_email_extracts_name_and_schedule(tmp_path: Path) -> None:
    """Forwarded QSR email: schedule block after 'Forwarded message'; name from line before header."""
    body = """---------- Forwarded message ---------
From: QSROnline.com Reporter <reporter@qsronline.com>
Date: Tue, Feb 24, 2026 at 2:57 PM
Subject: 333 Alameda - Alameda Schedule for Work Week 03/02/26 to 03/08/26
To: <dmitry.z1998@gmail.com>

Dmitry Zaripov,

333 Alameda - Alameda Schedule for work week 03/02/26 to 03/08/26:
[as of 02/24/26 04:52 PM]
Total Hours: 23.00

Monday 03/02
   200 Hourly  Barista
   08:30 AM-12:30 PM

Tuesday 03/03
   OFF

Wednesday 03/04
   OFF

Thursday 03/05
   200 Hourly  Barista
   06:30 AM-01:30 PM

Friday 03/06
   OFF

Saturday 03/07
   300 Shift Supervisor
   07:00 AM-02:00 PM

Sunday 03/08
   200 Hourly  Barista
   07:00 AM-12:00 PM
"""
    eml = tmp_path / "forwarded.eml"
    eml.write_text(
        "MIME-Version: 1.0\nContent-Type: text/plain; charset=UTF-8\n\n" + body,
        encoding="utf-8",
    )
    raw = parse_eml(eml)
    assert raw.employee_full_name == "Dmitry Zaripov"
    assert "333 Alameda" in raw.location_header
    assert raw.week_start_str == "03/02/26"
    assert raw.week_end_str == "03/08/26"
    assert raw.total_hours_str == "23.00"
    assert len(raw.shifts) == 7


def test_parse_eml_raises_when_no_name_before_header(tmp_path: Path) -> None:
    """When every line before the schedule header is a forward artifact, parser raises."""
    body = """---------- Forwarded message ---------
From: nobody@example.com
333 Alameda - Alameda Schedule for work week 03/02/26 to 03/08/26:
Total Hours: 23.00
Monday 03/02
   OFF
"""
    eml = tmp_path / "no_name.eml"
    eml.write_text(
        "MIME-Version: 1.0\nContent-Type: text/plain\n\n" + body,
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="employee name"):
        parse_eml(eml)
