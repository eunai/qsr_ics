"""Integration test: DB -> ICS export (Export_ICS module)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from icalendar import Calendar

from qsr_ics.export import export_work_week_to_ics
from qsr_ics.ingestion.eml_parser import parse_eml
from qsr_ics.normalization.normalizer import normalize_schedule
from qsr_ics.persistence.repository import ScheduleRepository
from qsr_ics.validation.validator import validate_schedule


def test_db_to_ics(sample_eml_path: Path, in_memory_db: sqlite3.Connection, tmp_path: Path) -> None:
    raw = parse_eml(sample_eml_path)
    normalized = normalize_schedule(raw)
    validated = validate_schedule(normalized)

    repo = ScheduleRepository(in_memory_db)
    ww_id, _, _, _ = repo.save_work_week(validated)

    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)
    assert output == tmp_path / "Jane_D" / "Jane_D_2026-02-16_2026-02-22.ics"

    calendar = Calendar.from_ical(output.read_bytes())
    events = [component for component in calendar.walk() if component.name == "VEVENT"]
    assert len(events) == 4

    first = events[0]
    assert str(first.get("uid"))
    assert str(first.get("summary")) == "100"


def test_db_to_ics_with_alias(
    sample_eml_path: Path, in_memory_db: sqlite3.Connection, tmp_path: Path
) -> None:
    raw = parse_eml(sample_eml_path)
    normalized = normalize_schedule(raw)
    validated = validate_schedule(normalized)

    repo = ScheduleRepository(in_memory_db)
    ww_id, _, _, _ = repo.save_work_week(validated)

    locations = repo.list_locations()
    repo.set_location_alias(locations[0][0], "Work @ Little Tokyo")

    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)
    calendar = Calendar.from_ical(output.read_bytes())
    events = [component for component in calendar.walk() if component.name == "VEVENT"]
    assert len(events) == 4
    assert str(events[0].get("summary")) == "Work @ Little Tokyo"
    assert str(events[0].get("location")) == "100 - TestTown"
