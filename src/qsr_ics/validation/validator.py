"""Validate normalized schedule data before persistence."""

from __future__ import annotations

from qsr_ics.models import NormalizedSchedule


class ValidationError(Exception):
    """Raised when schedule data fails validation."""


def validate_schedule(schedule: NormalizedSchedule) -> NormalizedSchedule:
    """Validate a NormalizedSchedule and return it if valid.

    Raises ValidationError for any constraint violation.
    """
    errors: list[str] = []

    if not schedule.employee_display_name:
        errors.append("employee_display_name is empty.")

    if len(schedule.employee_hash) != 64:
        errors.append("employee_hash must be a 64-character hex string.")

    if not schedule.location_code:
        errors.append("location_code is empty.")

    if not schedule.building_nickname:
        errors.append("building_nickname is empty.")

    if schedule.week_start >= schedule.week_end:
        errors.append("week_start must be before week_end.")

    if schedule.week_start.weekday() != 0:
        errors.append(f"week_start must be a Monday (got {schedule.week_start.strftime('%A')}).")

    if schedule.week_end.weekday() != 6:
        errors.append(f"week_end must be a Sunday (got {schedule.week_end.strftime('%A')}).")

    if len(schedule.shifts) != 7:
        errors.append(f"Expected 7 shifts (one per day), got {len(schedule.shifts)}.")

    if schedule.total_hours < 0:
        errors.append("total_hours must be >= 0.")

    for shift in schedule.shifts:
        if shift.shift_date < schedule.week_start or shift.shift_date > schedule.week_end:
            errors.append(
                f"Shift date {shift.shift_date} is outside week "
                f"[{schedule.week_start}, {schedule.week_end}]."
            )
        if not shift.is_off and shift.shift_start is None:
            errors.append(f"Non-OFF shift on {shift.shift_date} has no start time.")
        if not shift.is_off and shift.shift_end is None:
            errors.append(f"Non-OFF shift on {shift.shift_date} has no end time.")

    if errors:
        raise ValidationError("; ".join(errors))

    return schedule
