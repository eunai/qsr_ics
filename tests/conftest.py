"""Pytest configuration and shared fixtures."""

import os
import sqlite3
from datetime import date, time
from pathlib import Path

import pytest

from qsr_ics.models import NormalizedSchedule, NormalizedShift, RawSchedule, RawShift
from qsr_ics.persistence.schema import init_db


@pytest.fixture(autouse=True)
def _isolate_env(tmp_path: Path) -> None:
    """Use temp directories for LOG_DIR and DATABASE_PATH so tests are isolated."""
    os.environ["LOG_DIR"] = str(tmp_path / "logs")
    os.environ["DATABASE_PATH"] = str(tmp_path / "data" / "test.db")


@pytest.fixture
def fixtures_dir() -> Path:
    """Path to tests/fixtures/."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_eml_path(fixtures_dir: Path) -> Path:
    """Path to the synthetic sample schedule EML."""
    return fixtures_dir / "sample_schedule.eml"


@pytest.fixture
def in_memory_db() -> sqlite3.Connection:
    """An in-memory SQLite database with schema initialized."""
    conn = init_db(":memory:")
    yield conn  # type: ignore[misc]
    conn.close()


@pytest.fixture
def sample_raw_schedule() -> RawSchedule:
    """A synthetic RawSchedule for testing normalization."""
    return RawSchedule(
        employee_full_name="Jane Doe",
        location_header="100 TestTown - TestTown Schedule for work week 02/16/26 to 02/22/26:",
        week_start_str="02/16/26",
        week_end_str="02/22/26",
        total_hours_str="32.00",
        shifts=[
            RawShift("Monday", "02/16", "100 Hourly  Barista", "08:00 AM-04:00 PM", False),
            RawShift("Tuesday", "02/17", None, None, True),
            RawShift("Wednesday", "02/18", "100 Hourly  Barista", "08:00 AM-04:00 PM", False),
            RawShift("Thursday", "02/19", "200 Shift Supervisor", "06:00 AM-02:00 PM", False),
            RawShift("Friday", "02/20", "200 Shift Supervisor", "06:00 AM-02:00 PM", False),
            RawShift("Saturday", "02/21", None, None, True),
            RawShift("Sunday", "02/22", None, None, True),
        ],
    )


@pytest.fixture
def sample_normalized_schedule() -> NormalizedSchedule:
    """A synthetic NormalizedSchedule for testing validation/persistence."""
    return NormalizedSchedule(
        employee_display_name="Jane D",
        employee_hash="04f8996da763b7a969b1028ee3007569eaf3a635486ddab211d512c85b9df8fb",
        location_code="100",
        building_nickname="TestTown",
        week_start=date(2026, 2, 16),
        week_end=date(2026, 2, 22),
        total_hours=32.0,
        shifts=[
            NormalizedShift(
                date(2026, 2, 16),
                "Monday",
                "100",
                "Hourly Barista",
                time(8, 0),
                time(16, 0),
                False,
            ),
            NormalizedShift(date(2026, 2, 17), "Tuesday", "", "", None, None, True),
            NormalizedShift(
                date(2026, 2, 18),
                "Wednesday",
                "100",
                "Hourly Barista",
                time(8, 0),
                time(16, 0),
                False,
            ),
            NormalizedShift(
                date(2026, 2, 19),
                "Thursday",
                "200",
                "Shift Supervisor",
                time(6, 0),
                time(14, 0),
                False,
            ),
            NormalizedShift(
                date(2026, 2, 20),
                "Friday",
                "200",
                "Shift Supervisor",
                time(6, 0),
                time(14, 0),
                False,
            ),
            NormalizedShift(date(2026, 2, 21), "Saturday", "", "", None, None, True),
            NormalizedShift(date(2026, 2, 22), "Sunday", "", "", None, None, True),
        ],
    )
