"""Normalize raw schedule data: names, hashes, dates, times, roles."""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, time

from qsr_ics.models import NormalizedSchedule, NormalizedShift, RawSchedule, RawShift

_HEADER_PATTERN = re.compile(
    r"^(\d+)\s+(.+?)\s*-\s*.+?Schedule for [Ww]ork [Ww]eek"
)
_ROLE_PATTERN = re.compile(r"^(\d+)\s+(.+)$")
_TIME_RANGE_PATTERN = re.compile(
    r"^(\d{1,2}:\d{2}\s*[AP]M)\s*-\s*(\d{1,2}:\d{2}\s*[AP]M)$"
)


def build_employee_hash(full_name: str) -> str:
    """SHA256 hex digest of the lowercased, stripped full name."""
    normalized = full_name.strip().lower()
    return hashlib.sha256(normalized.encode()).hexdigest()


def build_display_name(full_name: str) -> str:
    """Minimized identifier: first name + last initial (e.g. 'Francisco S')."""
    parts = full_name.strip().split()
    if len(parts) < 2:
        return full_name.strip()
    return f"{parts[0]} {parts[-1][0]}"


def parse_date_mm_dd_yy(date_str: str) -> date:
    """Parse MM/DD/YY into a date, treating YY < 70 as 20YY."""
    return datetime.strptime(date_str, "%m/%d/%y").date()


def parse_date_mm_dd(date_str: str, year: int) -> date:
    """Parse MM/DD with a known year."""
    month, day = date_str.split("/")
    return date(year, int(month), int(day))


def parse_time(time_str: str) -> time:
    """Parse 'HH:MM AM' or 'HH:MM PM' into a time object."""
    return datetime.strptime(time_str.strip(), "%I:%M %p").time()


def parse_location(header: str) -> tuple[str, str]:
    """Extract (location_code, building_nickname) from the header line."""
    m = _HEADER_PATTERN.match(header)
    if not m:
        raise ValueError(f"Cannot parse location from header: {header!r}")
    return m.group(1), m.group(2).strip()


def parse_role(role_line: str) -> tuple[str, str]:
    """Parse 'NNN Role Name' into (role_code, role_name)."""
    m = _ROLE_PATTERN.match(role_line.strip())
    if not m:
        raise ValueError(f"Cannot parse role from line: {role_line!r}")
    return m.group(1), re.sub(r"\s+", " ", m.group(2)).strip()


def parse_time_range(time_line: str) -> tuple[time, time]:
    """Parse 'HH:MM AM-HH:MM PM' into (start_time, end_time)."""
    m = _TIME_RANGE_PATTERN.match(time_line.strip())
    if not m:
        raise ValueError(f"Cannot parse time range: {time_line!r}")
    return parse_time(m.group(1)), parse_time(m.group(2))


def _normalize_shift(raw: RawShift, year: int) -> NormalizedShift:
    """Normalize a single raw shift entry."""
    shift_date = parse_date_mm_dd(raw.date_str, year)

    if raw.is_off:
        return NormalizedShift(
            shift_date=shift_date,
            day_name=raw.day_name,
            role_code="",
            role_name="",
            shift_start=None,
            shift_end=None,
            is_off=True,
        )

    role_code, role_name = parse_role(raw.role_line) if raw.role_line else ("", "")
    shift_start, shift_end = parse_time_range(raw.time_line) if raw.time_line else (None, None)

    return NormalizedShift(
        shift_date=shift_date,
        day_name=raw.day_name,
        role_code=role_code,
        role_name=role_name,
        shift_start=shift_start,
        shift_end=shift_end,
        is_off=False,
    )


def normalize_schedule(raw: RawSchedule) -> NormalizedSchedule:
    """Transform a RawSchedule into a NormalizedSchedule."""
    employee_hash = build_employee_hash(raw.employee_full_name)
    display_name = build_display_name(raw.employee_full_name)
    location_code, building_nickname = parse_location(raw.location_header)
    week_start = parse_date_mm_dd_yy(raw.week_start_str)
    week_end = parse_date_mm_dd_yy(raw.week_end_str)
    total_hours = float(raw.total_hours_str)

    shifts = [_normalize_shift(s, week_start.year) for s in raw.shifts]

    return NormalizedSchedule(
        employee_display_name=display_name,
        employee_hash=employee_hash,
        location_code=location_code,
        building_nickname=building_nickname,
        week_start=week_start,
        week_end=week_end,
        total_hours=total_hours,
        shifts=shifts,
    )
