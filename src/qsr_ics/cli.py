"""CLI entrypoint: Typer + Rich. No business logic in CLI (project_spec §5)."""

from __future__ import annotations

import logging
import typing
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table
from typer.core import TyperGroup

from qsr_ics.config import (
    RETENTION_DAYS_LOGS,
    RETENTION_DAYS_SCHEDULE,
    TIMEZONE,
    get_database_path,
    get_log_dir_path,
)
from qsr_ics.export import export_work_week_to_ics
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
from qsr_ics.retention import clean_log_retention, clean_schedule_retention
from qsr_ics.validation import ValidationError, validate_schedule

_MULTI_EML_SEPARATOR = "\0"


class _SequentialEmlGroup(TyperGroup):
    """Normalize `--eml file1 file2` into one token before command resolution."""

    def parse_args(self, ctx: typing.Any, args: list[str]) -> list[str]:
        eml_flag_index = next(
            (idx for idx, token in enumerate(args) if token in {"--eml", "-e"}),
            None,
        )
        if eml_flag_index is None:
            return super().parse_args(ctx, args)

        first_value_index = eml_flag_index + 1
        if first_value_index >= len(args):
            return super().parse_args(ctx, args)

        eml_tokens = [args[first_value_index]]
        known_commands = set(self.commands.keys())
        idx = first_value_index + 1
        while idx < len(args):
            token = args[idx]
            if token.startswith("-") or token in known_commands:
                break
            eml_tokens.append(token)
            idx += 1

        if len(eml_tokens) == 1:
            return super().parse_args(ctx, args)

        rewritten_args = (
            args[:first_value_index]
            + [_MULTI_EML_SEPARATOR.join(eml_tokens)]
            + args[idx:]
        )
        return super().parse_args(ctx, rewritten_args)


app = typer.Typer(
    name="qsr_ics",
    help="QSR schedule .eml → weekly .ics calendar files.",
    add_completion=False,
    cls=_SequentialEmlGroup,
    context_settings={"allow_extra_args": True},
)
alias_app = typer.Typer(help="Manage location aliases for ICS event titles.")
app.add_typer(alias_app, name="alias")

console = Console()
logger = logging.getLogger("qsr_ics")


def _sanitize_path_token(value: str) -> str:
    """Convert text to a filesystem-friendly token for directories."""
    normalized = "".join(ch if ch.isalnum() else "_" for ch in value.strip())
    compact = "_".join(part for part in normalized.split("_") if part)
    return compact or "employee"


def _run_startup_retention_cleanup() -> None:
    """Run retention cleanup at startup without interrupting CLI execution."""
    db_path = get_database_path()
    log_dir = get_log_dir_path()
    try:
        cleaned_schedules = clean_schedule_retention(db_path, RETENTION_DAYS_SCHEDULE)
        cleaned_logs = clean_log_retention(log_dir, RETENTION_DAYS_LOGS)
        logger.info(
            "retention cleanup complete",
            extra={
                "stage": "retention",
                "employee_hash": "",
                "status": "ok",
                "cleaned_work_weeks": cleaned_schedules,
                "cleaned_logs": cleaned_logs,
            },
        )
    except Exception:
        logger.exception(
            "retention cleanup failed",
            extra={"stage": "retention", "employee_hash": "", "status": "error"},
        )


def _maybe_enrich_location(repo: ScheduleRepository, work_week_id: int) -> bool:
    """Prompt to add full address when none is stored. Returns False if user chose q (quit)."""
    meta = repo.get_export_work_week(work_week_id)
    if meta is None:
        return True

    (
        _name,
        _hash,
        _employee_alias,
        location_code,
        building_nickname,
        _ws,
        _we,
        _alias,
        full_address,
    ) = meta
    if full_address and full_address.strip():
        return True

    partial = f"{location_code} - {building_nickname}"
    choice = typer.prompt(
        f"Location detected: {partial}\nWould you like to add full address details? (Y/n/q)",
        default="n",
    ).strip().lower()
    if choice == "q":
        return False
    if choice != "y":
        return True

    console.print(
        "Line 1: Venue (optional). Then address lines. Empty line to finish."
    )
    lines: list[str] = []
    while True:
        try:
            line = input().strip()
        except EOFError:
            break
        if not line:
            break
        lines.append(line)
    if lines:
        repo.set_location_full_address(location_code, building_nickname, "\n".join(lines))
        console.print("[green]Full address saved.[/green]")
    return True


def _maybe_offer_alias(repo: ScheduleRepository, work_week_id: int) -> None:
    """Prompt to set a location alias when one isn't configured yet."""
    meta = repo.get_export_work_week(work_week_id)
    if meta is None:
        return

    (
        _name,
        _hash,
        _employee_alias,
        location_code,
        building_nickname,
        _ws,
        _we,
        alias,
        _full_address,
    ) = meta
    if alias:
        return

    should_set = typer.confirm(
        f"Set an alias for {location_code} - {building_nickname}?", default=False
    )
    if not should_set:
        return

    new_alias = typer.prompt("Alias").strip()
    if not new_alias:
        return

    locations = repo.list_locations()
    loc = next(
        (
            row
            for row in locations
            if row[1] == location_code and row[2] == building_nickname
        ),
        None,
    )
    if loc is not None:
        repo.set_location_alias(loc[0], new_alias)
        console.print(f"[green]Alias set:[/green] {new_alias}")


def _maybe_offer_export(
    repo: ScheduleRepository, work_week_id: int, eml_path: Path | None = None
) -> None:
    """Offer ICS export only when DB has at least one employee and one schedule."""
    if not repo.can_offer_export():
        return

    should_export = typer.confirm("Export this schedule to .ics?", default=False)
    if not should_export:
        return

    export_meta = repo.get_export_work_week(work_week_id)
    if export_meta is None:
        return

    (
        employee_display_name,
        employee_hash,
        employee_alias,
        _location_code,
        _building_nickname,
        _week_start,
        _week_end,
        _location_alias,
        _full_address,
    ) = export_meta

    if not employee_alias:
        should_set_employee_alias = typer.confirm(
            f"Set employee alias for exports (example: {employee_display_name} -> francis)?",
            default=False,
        )
        if should_set_employee_alias:
            new_employee_alias = typer.prompt("Employee alias").strip()
            if new_employee_alias:
                repo.set_employee_alias_by_hash(employee_hash, new_employee_alias)
                employee_alias = new_employee_alias
                console.print(f"[green]Employee alias set:[/green] {new_employee_alias}")

    if eml_path is not None:
        default_dir = eml_path.parent.parent / "export"
    else:
        default_dir = Path.cwd() / "export"

    output_input = typer.prompt("Output directory", default=str(default_dir)).strip()
    output_dir = Path(output_input)
    output_path = export_work_week_to_ics(
        repo=repo,
        work_week_id=work_week_id,
        timezone_name=TIMEZONE,
        output_dir=output_dir,
    )
    console.print(f"[green]ICS exported:[/green] {output_path}")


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
    ww_id = repo.save_work_week(validated)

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
    if not _maybe_enrich_location(repo, ww_id):
        conn.close()
        raise typer.Exit(0)
    _maybe_offer_alias(repo, ww_id)
    _maybe_offer_export(repo, ww_id, eml_path=eml_path)
    conn.close()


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
    if not _maybe_enrich_location(repo, ww_id):
        conn.close()
        return
    _maybe_offer_export(repo, ww_id)
    conn.close()


@alias_app.command("list")
def alias_list() -> None:
    """Show all locations and their aliases."""
    setup_logging()
    db_path = get_database_path()
    conn = init_db(str(db_path))
    repo = ScheduleRepository(conn)

    locations = repo.list_locations()
    conn.close()

    if not locations:
        console.print("[dim]No locations in database yet.[/dim]")
        raise typer.Exit(0)

    table = Table(title="Locations")
    table.add_column("ID", justify="right")
    table.add_column("Code")
    table.add_column("Building")
    table.add_column("Alias")

    for loc_id, code, building, alias in locations:
        table.add_row(str(loc_id), code, building, alias or "[dim]—[/dim]")

    console.print(table)


@alias_app.command("set")
def alias_set() -> None:
    """Interactively select a location and set its alias."""
    setup_logging()
    db_path = get_database_path()
    conn = init_db(str(db_path))
    repo = ScheduleRepository(conn)

    locations = repo.list_locations()
    if not locations:
        console.print("[dim]No locations in database yet.[/dim]")
        conn.close()
        raise typer.Exit(0)

    console.print("[bold]Select a location:[/bold]")
    for loc_id, code, building, alias in locations:
        current = f"  (alias: {alias})" if alias else ""
        console.print(f"  [{loc_id}] {code} - {building}{current}")

    loc_id_input = typer.prompt("Location ID")
    try:
        loc_id_int = int(loc_id_input)
    except ValueError:
        console.print("[red]Invalid ID.[/red]")
        conn.close()
        raise typer.Exit(1)

    if not any(loc_id == loc_id_int for loc_id, *_ in locations):
        console.print(f"[red]Location ID {loc_id_int} not found.[/red]")
        conn.close()
        raise typer.Exit(1)

    new_alias = typer.prompt("Alias (leave empty to clear)", default="").strip()
    repo.set_location_alias(loc_id_int, new_alias or None)
    conn.close()

    if new_alias:
        console.print(f"[green]Alias set:[/green] {new_alias}")
    else:
        console.print("[green]Alias cleared.[/green]")


@app.callback(invoke_without_command=True)  # type: ignore[untyped-decorator]
def main(
    ctx: typer.Context,
    eml: typing.Annotated[
        str | None,
        typer.Option(
            "--eml",
            "-e",
            help="Path to an .eml schedule file. Extra paths are processed sequentially.",
        ),
    ] = None,
) -> None:
    """Run qsr_ics: interactive (list employees, view schedule) or ingest --eml."""
    setup_logging()
    _run_startup_retention_cleanup()

    if ctx.invoked_subcommand is not None:
        return

    if eml is not None:
        eml_paths = [*(Path(token) for token in eml.split(_MULTI_EML_SEPARATOR))]
        for eml_path in eml_paths:
            _run_eml_pipeline(eml_path)
        raise typer.Exit(0)

    if ctx.args:
        console.print("[red]Unexpected arguments. Use --eml <path> [more .eml paths].[/red]")
        raise typer.Exit(2)

    _run_interactive()
    raise typer.Exit(0)


if __name__ == "__main__":
    app()
