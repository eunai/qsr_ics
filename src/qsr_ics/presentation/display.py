"""Rich-based schedule and employee display for the CLI."""

from __future__ import annotations

from rich.console import Console
from rich.prompt import IntPrompt
from rich.table import Table

from qsr_ics.models import NormalizedSchedule
from qsr_ics.presentation.table_styles import (
    SHIFT_ROW_STYLES,
    SHIFT_TYPE_UPDATED,
    get_shift_row_style,
)


def display_schedule(
    console: Console,
    schedule: NormalizedSchedule,
    changed_row_indices: list[int] | None = None,
) -> None:
    """Render a NormalizedSchedule as a Rich table.

    When changed_row_indices is provided, those rows are styled with the updated
    highlight (e.g. yellow #e9d4a6) to indicate they changed in this session.
    """
    title = (
        f"{schedule.location_code} {schedule.building_nickname}  |  "
        f"{schedule.employee_display_name}  |  "
        f"{schedule.week_start} to {schedule.week_end}  |  "
        f"{schedule.total_hours}h"
    )
    table = Table(title=title, show_lines=True)
    table.add_column("Day", style="bold")
    table.add_column("Date")
    table.add_column("Role")
    table.add_column("Start")
    table.add_column("End")

    updated_set = set(changed_row_indices or [])
    for idx, shift in enumerate(schedule.shifts):
        if idx in updated_set:
            row_style = SHIFT_ROW_STYLES[SHIFT_TYPE_UPDATED]
        else:
            row_style = get_shift_row_style(shift.is_off, shift.role_code)
        if shift.is_off:
            table.add_row(
                shift.day_name,
                str(shift.shift_date),
                "OFF",
                "",
                "",
                style=row_style,
            )
        else:
            role = f"{shift.role_code} {shift.role_name}" if shift.role_code else shift.role_name
            start = shift.shift_start.strftime("%I:%M %p") if shift.shift_start else ""
            end = shift.shift_end.strftime("%I:%M %p") if shift.shift_end else ""
            table.add_row(shift.day_name, str(shift.shift_date), role, start, end, style=row_style)

    console.print(table)


def display_employee_list(console: Console, employees: list[tuple[int, str, str]]) -> int | None:
    """Show a numbered list of employees and prompt for selection.

    Returns the employee id or None if the user cancels.
    """
    table = Table(title="Employees", show_lines=True)
    table.add_column("#", style="bold")
    table.add_column("Name")

    for idx, (emp_id, name, _hash) in enumerate(employees, 1):
        table.add_row(str(idx), name)

    console.print(table)

    try:
        choice = IntPrompt.ask(
            "Select employee number (0 to cancel)",
            default=0,
            console=console,
        )
    except (KeyboardInterrupt, EOFError):
        return None

    if choice < 1 or choice > len(employees):
        return None
    return employees[choice - 1][0]


def display_employee_weeks(
    console: Console, weeks: list[tuple[int, str, str, float]]
) -> int | None:
    """Show a numbered list of work weeks and prompt for selection.

    Returns the work_week id or None if the user cancels.
    """
    table = Table(title="Work Weeks", show_lines=True)
    table.add_column("#", style="bold")
    table.add_column("Week Start")
    table.add_column("Week End")
    table.add_column("Hours", justify="right")

    for idx, (ww_id, start, end, hours) in enumerate(weeks, 1):
        table.add_row(str(idx), start, end, f"{hours:.2f}")

    console.print(table)

    try:
        choice = IntPrompt.ask(
            "Select week number (0 to cancel)",
            default=0,
            console=console,
        )
    except (KeyboardInterrupt, EOFError):
        return None

    if choice < 1 or choice > len(weeks):
        return None
    return weeks[choice - 1][0]


def display_shifts_from_db(
    console: Console,
    shifts: list[tuple[int, str, str, str, str, str | None, str | None, int]],
    employee_name: str,
    week_label: str,
) -> None:
    """Render shifts loaded from the database as a Rich table."""
    table = Table(title=f"{employee_name} — {week_label}", show_lines=True)
    table.add_column("Day", style="bold")
    table.add_column("Date")
    table.add_column("Role")
    table.add_column("Start")
    table.add_column("End")

    for _id, s_date, day, r_code, r_name, s_start, s_end, is_off in shifts:
        row_style = get_shift_row_style(bool(is_off), r_code or "")
        if is_off:
            table.add_row(day, s_date, "OFF", "", "", style=row_style)
        else:
            role = f"{r_code} {r_name}" if r_code else r_name
            table.add_row(day, s_date, role, s_start or "", s_end or "", style=row_style)

    console.print(table)
