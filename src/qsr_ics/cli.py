"""CLI entrypoint: Typer + Rich. No business logic in CLI (project_spec §5)."""

from __future__ import annotations

import logging
import typing
from pathlib import Path

import typer
from rich.console import Console

from qsr_ics.config import get_database_path
from qsr_ics.ingestion import parse_eml
from qsr_ics.logging_config import setup_logging
from qsr_ics.normalization import normalize_schedule
from qsr_ics.persistence import ScheduleRepository, init_db
from qsr_ics.presentation import (
    display_employee_list,
    display_employee_weeks,
    display_schedule,
    display_shifts_from_db,
)
from qsr_ics.validation import ValidationError, validate_schedule

app = typer.Typer(
    name="qsr_ics",
    help="QSR schedule .eml → weekly .ics calendar files.",
    add_completion=False,
)
console = Console()
logger = logging.getLogger("qsr_ics")


def _run_eml_pipeline(eml_path: Path) -> None:
    """Ingest → normalize → validate → persist → display."""
    if not eml_path.exists():
        console.print(f"[red]File not found:[/red] {eml_path}")
        raise typer.Exit(1)

    if eml_path.suffix.lower() != ".eml":
        console.print(f"[red]Expected .eml file, got:[/red] {eml_path.suffix}")
        raise typer.Exit(1)

    raw = parse_eml(eml_path)
    logger.info("ingestion complete", extra={"stage": "ingestion", "employee_hash": ""})

    normalized = normalize_schedule(raw)
    logger.info(
        "normalization complete",
        extra={
            "stage": "normalization",
            "employee_hash": normalized.employee_hash,
            "week_start": str(normalized.week_start),
        },
    )

    try:
        validated = validate_schedule(normalized)
    except ValidationError as exc:
        console.print(f"[red]Validation failed:[/red] {exc}")
        logger.error(
            "validation failed",
            extra={
                "stage": "validation",
                "employee_hash": normalized.employee_hash,
                "week_start": str(normalized.week_start),
                "error_code": "VALIDATION_ERROR",
            },
        )
        raise typer.Exit(1) from exc

    db_path = get_database_path()
    conn = init_db(str(db_path))
    repo = ScheduleRepository(conn)
    repo.save_work_week(validated)
    conn.close()

    logger.info(
        "persistence complete",
        extra={
            "stage": "persistence",
            "employee_hash": validated.employee_hash,
            "week_start": str(validated.week_start),
            "status": "saved",
        },
    )

    display_schedule(console, validated)
    console.print("[green]Schedule saved successfully.[/green]")


def _run_interactive() -> None:
    """Flagless mode: list employees, prompt, display schedule from DB."""
    db_path = get_database_path()
    conn = init_db(str(db_path))
    repo = ScheduleRepository(conn)

    employees = repo.list_employees()
    if not employees:
        console.print("[dim]No employees or schedules in database yet.[/dim]")
        console.print("  Add schedule data with: python -m qsr_ics --eml path/to/file.eml")
        conn.close()
        return

    emp_id = display_employee_list(console, employees)
    if emp_id is None:
        conn.close()
        return

    weeks = repo.get_work_weeks_for_employee(emp_id)
    if not weeks:
        console.print("[dim]No work weeks found for this employee.[/dim]")
        conn.close()
        return

    ww_id = display_employee_weeks(console, weeks)
    if ww_id is None:
        conn.close()
        return

    shifts = repo.get_shifts_for_work_week(ww_id)
    emp_name = next((name for eid, name, _h in employees if eid == emp_id), "")
    week_row = next((w for w in weeks if w[0] == ww_id), None)
    week_label = f"{week_row[1]} to {week_row[2]}" if week_row else ""

    display_shifts_from_db(console, shifts, emp_name, week_label)
    conn.close()


@app.callback(invoke_without_command=True)  # type: ignore[untyped-decorator]
def main(
    ctx: typer.Context,
    eml: typing.Annotated[
        Path | None,
        typer.Option("--eml", "-e", help="Path to an .eml schedule file."),
    ] = None,
) -> None:
    """Run qsr_ics: interactive (list employees, view schedule) or ingest --eml."""
    setup_logging()

    if ctx.invoked_subcommand is not None:
        return

    if eml is not None:
        _run_eml_pipeline(eml)
        raise typer.Exit(0)

    _run_interactive()
    raise typer.Exit(0)


if __name__ == "__main__":
    app()
