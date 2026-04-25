"""Unit tests for ICS export module (Export_ICS module)."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path

from icalendar import Calendar

from qsr_ics.export import build_deterministic_uid, build_export_filename, export_work_week_to_ics
from qsr_ics.models import NormalizedSchedule
from qsr_ics.persistence.repository import ScheduleRepository


def _save_schedule(conn: sqlite3.Connection, schedule: NormalizedSchedule) -> int:
    repo = ScheduleRepository(conn)
    ww_id, _, _, _ = repo.save_work_week(schedule)
    return ww_id


def test_build_deterministic_uid_is_stable() -> None:
    uid_1 = build_deterministic_uid("abc123", "2026-02-16", "08:00:00")
    uid_2 = build_deterministic_uid("abc123", "2026-02-16", "08:00:00")
    uid_3 = build_deterministic_uid("abc123", "2026-02-16", "09:00:00")
    assert uid_1 == uid_2
    assert uid_1 != uid_3


def test_build_export_filename_format() -> None:
    filename = build_export_filename("Jane D", "2026-02-16", "2026-02-22")
    assert filename == "Jane_D_2026-02-16_2026-02-22.ics"


def test_export_work_week_to_ics_structure_and_timezone(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)
    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)
    assert output == tmp_path / "Jane_D" / "Jane_D_2026-02-16_2026-02-22.ics"
    assert output.exists()

    calendar = Calendar.from_ical(output.read_bytes())
    components = list(calendar.walk())
    component_names = {component.name for component in components}
    assert "VTIMEZONE" in component_names

    events = [c for c in components if c.name == "VEVENT"]
    assert len(events) == 4  # 7 shifts total, 3 OFF excluded

    first = events[0]
    assert str(first.get("summary")) == "100"
    assert str(first.get("location")) == "100 - TestTown"
    assert first.get("description") is None

    dtstart = first.decoded("dtstart")
    dtend = first.decoded("dtend")
    assert dtstart.tzinfo is not None
    assert dtend.tzinfo is not None


def test_vtimezone_has_standard_subcomponent(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)
    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)

    calendar = Calendar.from_ical(output.read_bytes())
    vtimezones = [c for c in calendar.walk() if c.name == "VTIMEZONE"]
    assert len(vtimezones) == 1
    vtz = vtimezones[0]
    assert str(vtz.get("tzid")) == "America/Los_Angeles"

    sub_names = {sub.name for sub in vtz.subcomponents}
    assert "STANDARD" in sub_names
    assert "DAYLIGHT" in sub_names


def test_events_use_tzid_not_utc_z(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    """DTSTART/DTEND must use TZID=America/Los_Angeles, not the Z (UTC) suffix."""
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)
    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)

    raw_ics = output.read_text(encoding="utf-8")
    assert "TZID=America/Los_Angeles" in raw_ics
    for line in raw_ics.splitlines():
        if line.startswith("DTSTART") or line.startswith("DTEND"):
            assert not line.endswith("Z"), f"UTC Z suffix found in: {line}"


def test_export_uses_alias_in_summary(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)

    locations = repo.list_locations()
    loc_id = locations[0][0]
    repo.set_location_alias(loc_id, "Work @ Little Tokyo")

    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)
    calendar = Calendar.from_ical(output.read_bytes())
    events = [c for c in calendar.walk() if c.name == "VEVENT"]
    assert len(events) > 0
    assert str(events[0].get("summary")) == "Work @ Little Tokyo"


def test_export_uses_employee_alias_in_filename(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)
    repo.set_employee_alias_by_hash(sample_normalized_schedule.employee_hash, "francis")

    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)
    assert output.name == "francis_2026-02-16_2026-02-22.ics"
    assert output.parent.name == "francis"
    assert output.parent.parent == tmp_path


def test_two_employees_export_to_sibling_subfolders(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    """subfolder-two-employees: two different employees produce two sibling subfolders."""
    repo = ScheduleRepository(in_memory_db)
    ww_jane = _save_schedule(in_memory_db, sample_normalized_schedule)
    bob_sched = replace(
        sample_normalized_schedule,
        employee_display_name="Bob X",
        employee_hash="0" * 64,
    )
    ww_bob = _save_schedule(in_memory_db, bob_sched)

    out_jane = export_work_week_to_ics(repo, ww_jane, "America/Los_Angeles", tmp_path)
    out_bob = export_work_week_to_ics(repo, ww_bob, "America/Los_Angeles", tmp_path)

    assert out_jane.parent.name == "Jane_D"
    assert out_bob.parent.name == "Bob_X"
    assert out_jane.parent != out_bob.parent
    assert not list(tmp_path.glob("*.ics"))


def test_export_uses_full_address_when_set(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    """When full_address is set on the location, ICS LOCATION uses it."""
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)
    repo.set_location_full_address(
        sample_normalized_schedule.location_code,
        sample_normalized_schedule.building_nickname,
        "The Coffee Bean & Tea Leaf\n333 S Alameda St, Unit 108\nLos Angeles, CA 90013",
    )

    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)
    calendar = Calendar.from_ical(output.read_bytes())
    events = [c for c in calendar.walk() if c.name == "VEVENT"]
    assert len(events) > 0
    location = str(events[0].get("location"))
    assert "The Coffee Bean" in location
    assert "333 S Alameda" in location
    assert "90013" in location


def test_export_falls_back_to_partial_location_when_no_full_address(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    """When full_address is not set, ICS LOCATION is {location_code} - {building_nickname}."""
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)

    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)
    calendar = Calendar.from_ical(output.read_bytes())
    events = [c for c in calendar.walk() if c.name == "VEVENT"]
    assert len(events) > 0
    assert str(events[0].get("location")) == "100 - TestTown"


def test_export_falls_back_to_location_code_when_no_alias(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)

    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)
    calendar = Calendar.from_ical(output.read_bytes())
    events = [c for c in calendar.walk() if c.name == "VEVENT"]
    assert len(events) > 0
    assert str(events[0].get("summary")) == "100"


def test_export_ics_has_crlf_and_no_method(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    """Exported file uses CRLF (RFC 5545) and omits METHOD so iOS imports events directly."""
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)
    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)
    raw = output.read_bytes()
    assert b"METHOD" not in raw
    assert b"\r\n" in raw
    assert b"\n" not in raw.replace(b"\r\n", b"")
    calendar = Calendar.from_ical(raw)
    assert calendar.get("method") is None


def test_export_ics_has_ios_friendly_event_properties(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)
    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)

    raw = output.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")

    calendar = Calendar.from_ical(raw)
    events = [c for c in calendar.walk() if c.name == "VEVENT"]
    assert events
    event = events[0]
    assert str(event.get("status")) == "CONFIRMED"
    assert int(event.get("sequence")) == 0
    assert str(event.get("transp")) == "OPAQUE"
    assert str(event.get("summary")).strip() != ""


def test_export_summary_never_contains_emoji_or_auto_appended_suffix(
    in_memory_db: sqlite3.Connection,
    sample_normalized_schedule: NormalizedSchedule,
    tmp_path: Path,
) -> None:
    """SUMMARY is built from alias/code only; no emoji or other characters are appended."""
    ww_id = _save_schedule(in_memory_db, sample_normalized_schedule)
    repo = ScheduleRepository(in_memory_db)
    output = export_work_week_to_ics(repo, ww_id, "America/Los_Angeles", tmp_path)

    calendar = Calendar.from_ical(output.read_bytes())
    events = [c for c in calendar.walk() if c.name == "VEVENT"]
    for event in events:
        summary = str(event.get("summary"))
        assert "☕" not in summary, f"SUMMARY must not contain emoji: {summary!r}"
        assert summary.strip() == summary, f"SUMMARY must be trimmed: {summary!r}"
