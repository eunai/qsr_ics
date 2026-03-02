"""Tests for presentation / Rich display functions."""

from io import StringIO

from rich.console import Console

from qsr_ics.models import NormalizedSchedule
from qsr_ics.presentation.display import display_schedule, display_shifts_from_db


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
