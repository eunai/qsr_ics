"""Pipeline data models for ingestion, normalization, and persistence stages."""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field


@dataclass(frozen=True)
class RawShift:
    """A single day entry as extracted from the EML body (pre-normalization)."""

    day_name: str
    date_str: str
    role_line: str | None
    time_line: str | None
    is_off: bool


@dataclass(frozen=True)
class RawSchedule:
    """Complete schedule payload extracted from an EML file (pre-normalization)."""

    employee_full_name: str
    location_header: str
    week_start_str: str
    week_end_str: str
    total_hours_str: str
    shifts: list[RawShift] = field(default_factory=list)


@dataclass(frozen=True)
class NormalizedShift:
    """A single shift after normalization (dates/times parsed, role split)."""

    shift_date: datetime.date
    day_name: str
    role_code: str
    role_name: str
    shift_start: datetime.time | None
    shift_end: datetime.time | None
    is_off: bool


@dataclass(frozen=True)
class NormalizedSchedule:
    """Fully normalized schedule ready for validation and persistence."""

    employee_display_name: str
    employee_hash: str
    location_code: str
    building_nickname: str
    week_start: datetime.date
    week_end: datetime.date
    total_hours: float
    shifts: list[NormalizedShift] = field(default_factory=list)
