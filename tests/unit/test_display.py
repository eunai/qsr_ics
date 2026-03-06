"""Tests for presentation / Rich display functions."""

from io import StringIO
from unittest.mock import patch

from rich.console import Console

from qsr_ics.models import NormalizedSchedule
from qsr_ics.presentation.display import (
    display_employee_list,
    display_employee_weeks,
    display_schedule,
    display_shifts_from_db,
)


def _make_console() -> tuple[Console, StringIO]:
    buf = StringIO()
    return Console(file=buf, force_terminal=True, width=120), buf


def test_display_schedule_renders_table(
    sample_normalized_schedule: NormalizedSchedule,
) -> None:
    console, buf = _make_console()
    display_schedule(console, sample_normalized_schedule)
    output = buf.getvalue()
    assert "Monday" in output
    assert "OFF" in output
    assert "Jane D" in output


def test_display_schedule_shows_times(
    sample_normalized_schedule: NormalizedSchedule,
) -> None:
    console, buf = _make_console()
    display_schedule(console, sample_normalized_schedule)
    output = buf.getvalue()
    assert "08:00 AM" in output


def test_display_schedule_with_changed_row_indices(
    sample_normalized_schedule: NormalizedSchedule,
) -> None:
    """Rows in changed_row_indices use updated highlight style."""
    console, buf = _make_console()
    display_schedule(
        console,
        sample_normalized_schedule,
        changed_row_indices=[0, 2],
    )
    output = buf.getvalue()
    assert "Monday" in output
    assert "Wednesday" in output


def test_display_shifts_from_db() -> None:
    console, buf = _make_console()
    shifts = [
        (1, "2026-02-16", "Monday", "100", "Barista", "08:00", "16:00", 0),
        (2, "2026-02-17", "Tuesday", "", "", None, None, 1),
    ]
    display_shifts_from_db(console, shifts, "Jane D", "2026-02-16 to 2026-02-22")  # type: ignore[arg-type]
    output = buf.getvalue()
    assert "Monday" in output
    assert "OFF" in output
    assert "Jane D" in output


def test_display_employee_list_returns_id_when_valid_choice() -> None:
    """Selecting a valid employee number returns that employee's id."""
    console, buf = _make_console()
    employees = [(10, "Alice", "hash1"), (20, "Bob", "hash2")]
    with patch("qsr_ics.presentation.display.IntPrompt") as mock_prompt:
        mock_prompt.ask.return_value = 1
        result = display_employee_list(console, employees)
    assert result == 10
    mock_prompt.ask.assert_called_once()
    output = buf.getvalue()
    assert "Alice" in output
    assert "Bob" in output


def test_display_employee_list_returns_none_when_cancel() -> None:
    """KeyboardInterrupt or EOFError returns None."""
    console, buf = _make_console()
    employees = [(10, "Alice", "hash1")]
    with patch("qsr_ics.presentation.display.IntPrompt") as mock_prompt:
        mock_prompt.ask.side_effect = KeyboardInterrupt
        result = display_employee_list(console, employees)
    assert result is None


def test_display_employee_list_returns_none_when_zero() -> None:
    """Selecting 0 returns None (cancel)."""
    console, buf = _make_console()
    employees = [(10, "Alice", "hash1")]
    with patch("qsr_ics.presentation.display.IntPrompt") as mock_prompt:
        mock_prompt.ask.return_value = 0
        result = display_employee_list(console, employees)
    assert result is None


def test_display_employee_list_returns_none_when_out_of_range() -> None:
    """Choice greater than list length returns None."""
    console, buf = _make_console()
    employees = [(10, "Alice", "hash1")]
    with patch("qsr_ics.presentation.display.IntPrompt") as mock_prompt:
        mock_prompt.ask.return_value = 5
        result = display_employee_list(console, employees)
    assert result is None


def test_display_employee_weeks_returns_id_when_valid_choice() -> None:
    """Selecting a valid week number returns that work_week id."""
    console, buf = _make_console()
    weeks = [(1, "2026-02-16", "2026-02-22", 40.0), (2, "2026-02-23", "2026-03-01", 32.0)]
    with patch("qsr_ics.presentation.display.IntPrompt") as mock_prompt:
        mock_prompt.ask.return_value = 2
        result = display_employee_weeks(console, weeks)
    assert result == 2
    mock_prompt.ask.assert_called_once()
    output = buf.getvalue()
    assert "2026-02-16" in output
    assert "2026-02-23" in output


def test_display_employee_weeks_returns_none_when_cancel() -> None:
    """KeyboardInterrupt returns None."""
    console, buf = _make_console()
    weeks = [(1, "2026-02-16", "2026-02-22", 40.0)]
    with patch("qsr_ics.presentation.display.IntPrompt") as mock_prompt:
        mock_prompt.ask.side_effect = EOFError
        result = display_employee_weeks(console, weeks)
    assert result is None


def test_display_employee_weeks_returns_none_when_invalid_choice() -> None:
    """Choice 0 or out of range returns None."""
    console, buf = _make_console()
    weeks = [(1, "2026-02-16", "2026-02-22", 40.0)]
    with patch("qsr_ics.presentation.display.IntPrompt") as mock_prompt:
        mock_prompt.ask.return_value = 0
        result = display_employee_weeks(console, weeks)
    assert result is None
