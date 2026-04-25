"""ICS export stage (Phase 03): DB work week -> .ics file."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from icalendar import Calendar, Event, Timezone, TimezoneDaylight, TimezoneStandard

from qsr_ics.persistence import ScheduleRepository


def _sanitize_summary(text: str) -> str:
    """Sanitize event summary for RFC 5545: strip and remove control characters.

    No suffix/prefix is appended. Ensures safe, printable content for SUMMARY.
    """
    s = text.strip()
    # Remove ASCII control characters (0x00-0x1F except tab 0x09).
    s = re.sub(r"[\x00-\x08\x0a-\x1f\x7f]", "", s)
    # Collapse internal runs of whitespace to a single space.
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _build_event_summary(location_alias: str | None, location_code: str) -> str:
    """Build the SUMMARY value for a VEVENT from location alias or code only.

    Returns alias when set and non-empty after sanitization, else location_code.
    No emoji or other characters are appended.
    """
    raw = (location_alias or "").strip() or (location_code or "").strip()
    return _sanitize_summary(raw)


def sanitize_employee_token(employee_display_name: str) -> str:
    """Convert display name or alias into a filesystem-friendly token.

    Used for export subfolder names and for the employee prefix in `.ics` filenames.
    """
    normalized = "".join(ch if ch.isalnum() else "_" for ch in employee_display_name.strip())
    compact = "_".join(part for part in normalized.split("_") if part)
    return compact or "employee"


def build_export_filename(employee_display_name: str, week_start: str, week_end: str) -> str:
    """Build output filename: {employee}_{week_start}_{week_end}.ics."""
    employee_token = sanitize_employee_token(employee_display_name)
    return f"{employee_token}_{week_start}_{week_end}.ics"


def build_deterministic_uid(employee_hash: str, shift_date: str, shift_start: str) -> str:
    """Build deterministic UID from employee_hash + date + start time."""
    raw = f"{employee_hash}{shift_date}{shift_start}".encode()
    return hashlib.sha256(raw).hexdigest()


def _build_vtimezone(timezone_name: str, year: int | None = None) -> Timezone:
    """Build a VTIMEZONE with STANDARD/DAYLIGHT sub-components from ZoneInfo."""
    tz = ZoneInfo(timezone_name)
    probe_year = year if year is not None else datetime.now(UTC).year

    jan = datetime(probe_year, 1, 15, 12, 0, 0, tzinfo=tz)
    jul = datetime(probe_year, 7, 15, 12, 0, 0, tzinfo=tz)
    std_offset = jan.utcoffset() or timedelta(0)
    dst_offset = jul.utcoffset() or timedelta(0)

    vtimezone = Timezone()  # type: ignore[no-untyped-call]
    vtimezone.add("tzid", timezone_name)
    vtimezone.add("x-lic-location", timezone_name)

    standard = TimezoneStandard()  # type: ignore[no-untyped-call]
    standard.add("dtstart", datetime(1970, 11, 1, 2, 0, 0))
    standard.add("tzoffsetfrom", dst_offset if std_offset != dst_offset else std_offset)
    standard.add("tzoffsetto", std_offset)
    standard.add("tzname", jan.tzname() or timezone_name)
    vtimezone.add_component(standard)

    if std_offset != dst_offset:
        daylight = TimezoneDaylight()  # type: ignore[no-untyped-call]
        daylight.add("dtstart", datetime(1970, 3, 8, 2, 0, 0))
        daylight.add("tzoffsetfrom", std_offset)
        daylight.add("tzoffsetto", dst_offset)
        daylight.add("tzname", jul.tzname() or timezone_name)
        vtimezone.add_component(daylight)

    return vtimezone


def _build_calendar(timezone_name: str, year: int | None = None) -> Calendar:
    calendar = Calendar()  # type: ignore[no-untyped-call]
    calendar.add("prodid", "-//qsr_ics//schedule export//EN")
    calendar.add("version", "2.0")
    calendar.add("calscale", "GREGORIAN")

    if timezone_name != "UTC":
        calendar.add_component(_build_vtimezone(timezone_name, year=year))

    return calendar


def _to_timezone_aware_datetime(shift_date: str, shift_time: str, timezone_name: str) -> datetime:
    local_tz = ZoneInfo(timezone_name)
    local_date = date.fromisoformat(shift_date)
    local_time = datetime.strptime(shift_time, "%H:%M:%S").time()
    return datetime.combine(local_date, local_time, tzinfo=local_tz)


def export_work_week_to_ics(
    repo: ScheduleRepository,
    work_week_id: int,
    timezone_name: str,
    output_dir: Path,
) -> Path:
    """Export one persisted work week to a single ICS file and return the file path."""
    export_meta = repo.get_export_work_week(work_week_id)
    if export_meta is None:
        raise ValueError(f"Work week id {work_week_id} was not found")

    (
        employee_display_name,
        employee_hash,
        employee_alias,
        location_code,
        building_nickname,
        week_start,
        week_end,
        location_alias,
        full_address,
    ) = export_meta
    shifts = repo.get_export_shifts_for_work_week(work_week_id)

    summary_label = _build_event_summary(location_alias, location_code)
    location_value = (
        full_address.strip()
        if full_address and full_address.strip()
        else f"{location_code} - {building_nickname}"
    )

    # Use work week year for VTIMEZONE so DST offsets match the exported period.
    week_year = int(week_start[:4]) if len(week_start) >= 4 else None
    calendar = _build_calendar(timezone_name, year=week_year)
    for shift_date, _day_name, shift_start, shift_end, is_off in shifts:
        if is_off or shift_start is None or shift_end is None:
            continue

        event = Event()  # type: ignore[no-untyped-call]
        event_start = _to_timezone_aware_datetime(shift_date, shift_start, timezone_name)
        event_end = _to_timezone_aware_datetime(shift_date, shift_end, timezone_name)
        event.add("uid", build_deterministic_uid(employee_hash, shift_date, shift_start))
        event.add("dtstamp", datetime.now(UTC))
        event.add("dtstart", event_start)
        event.add("dtend", event_end)
        event.add("summary", summary_label)
        event.add("location", location_value)
        # iOS-friendly event properties commonly expected by calendar clients.
        event.add("status", "CONFIRMED")
        event.add("sequence", 0)
        event.add("transp", "OPAQUE")
        calendar.add_component(event)

    output_dir.mkdir(parents=True, exist_ok=True)
    file_name_employee = employee_alias if employee_alias else employee_display_name
    employee_token = sanitize_employee_token(file_name_employee)
    employee_dir = output_dir / employee_token
    employee_dir.mkdir(parents=True, exist_ok=True)
    output_file = employee_dir / build_export_filename(file_name_employee, week_start, week_end)
    ical_bytes = calendar.to_ical()
    # RFC 5545: force canonical CRLF delimiters across platforms/serializers.
    if ical_bytes:
        normalized_newlines = ical_bytes.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        ical_bytes = normalized_newlines.replace(b"\n", b"\r\n")
    output_file.write_bytes(ical_bytes)
    return output_file
