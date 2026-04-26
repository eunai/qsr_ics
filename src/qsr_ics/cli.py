"""CLI entrypoint: Typer + Rich. No business logic in CLI (project_spec §5)."""

from __future__ import annotations

import hashlib
import logging
import typing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import typer
from rich.console import Console
from rich.prompt import IntPrompt
from rich.table import Table
from typer.core import TyperGroup

from qsr_ics.app_config import get_effective_app_root, get_inbox_path_for_app, load_user_config
from qsr_ics.config import (
    RETENTION_DAYS_LOGS,
    RETENTION_DAYS_SCHEDULE,
    TIMEZONE,
    get_database_path,
    get_export_output_dir,
    get_log_dir_path,
    set_export_output_dir,
)
from qsr_ics.export import export_work_week_to_ics
from qsr_ics.first_run import run_first_run_wizard_if_needed
from qsr_ics.ingestion import discover_eml_files, fingerprint_eml_file, parse_eml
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
from qsr_ics.settings_flow import run_settings_menu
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
            args[:first_value_index] + [_MULTI_EML_SEPARATOR.join(eml_tokens)] + args[idx:]
        )
        return super().parse_args(ctx, rewritten_args)


app = typer.Typer(
    name="qsr_ics",
    help=(
        "QSR schedule .eml → weekly .ics calendar files. "
        "Confirmations: (Y/n/a) — Y=yes, n=no, a=yes to all; Enter = default."
    ),
    add_completion=False,
    cls=_SequentialEmlGroup,
    context_settings={"allow_extra_args": True},
)
alias_app = typer.Typer(help="Manage location aliases for ICS event titles.")
app.add_typer(alias_app, name="alias")

console = Console()
logger = logging.getLogger("qsr_ics")

_YNA_SUFFIX = " (Y/n/a)"
_YN_SUFFIX = " (Y/n)"


@dataclass
class _BatchPromptState:
    """Tracks 'yes to all' choices across multiple .eml files in one run."""

    enrich_location: str | None = None  # None = ask; "y"/"n" = use for rest
    offer_alias: str | None = None
    offer_export: str | None = None
    set_employee_alias: str | None = None
    supersede_newer: str | None = (
        None  # None = ask; "y" = replace when newer for rest (set via "a")
    )


def _read_yna_prompt(prompt_message: str, default: str = "y") -> str:
    """Read a y/n/a confirmation; return "y", "n", or "a". Empty input → default."""
    raw: str = (
        typer.prompt(
            prompt_message + _YNA_SUFFIX,
            default=default,
            show_default=False,
        )
        .strip()
        .lower()
    )
    if not raw:
        return default
    first = raw[0]
    if first == "y":
        return "y"
    if first == "n":
        return "n"
    if first == "a":
        return "a"
    return default


def _read_yn_prompt(prompt_message: str, default: str = "y") -> str:
    """Read a y/n confirmation; return "y" or "n". Empty input -> default."""
    raw: str = (
        typer.prompt(
            prompt_message + _YN_SUFFIX,
            default=default,
            show_default=False,
        )
        .strip()
        .lower()
    )
    if not raw:
        return default
    first = raw[0]
    if first == "y":
        return "y"
    if first == "n":
        return "n"
    return default


def _parse_work_week_timestamp(value: str) -> datetime:
    """Parse work_weeks.generated_timestamp (SQLite TEXT) to UTC-aware datetime."""
    text = value.strip()
    if "T" in text:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    naive = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    return naive.replace(tzinfo=UTC)


def _path_fingerprint(path: Path) -> str:
    """Return a short non-reversible identifier for a source path."""
    digest = hashlib.sha256(str(path).encode("utf-8")).hexdigest()
    return digest[:12]


def _default_export_dir(_eml_path: Path | None) -> Path:
    return get_effective_app_root() / "export"


def _prompt_for_export_output_dir(default_dir: Path | None = None) -> Path | None:
    if default_dir is None:
        raw = typer.prompt(
            "Output directory (required; blank or no to cancel)",
            default="",
            show_default=False,
        ).strip()
    else:
        raw = typer.prompt("Output directory", default=str(default_dir)).strip()

    if not raw or raw.lower() in {"n", "no"}:
        console.print("[yellow]Export path is required; export skipped.[/yellow]")
        return None

    output_dir = Path(raw)
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        console.print(f"[red]Invalid output directory:[/red] {output_dir}")
        return None
    set_export_output_dir(output_dir)
    return output_dir


def _confirm_export_output_dir(eml_path: Path | None) -> Path | None:
    stored_dir = get_export_output_dir()
    if stored_dir is not None:
        choice = _read_yn_prompt(f"Export to saved path {stored_dir}?", default="y")
        if choice == "y":
            return stored_dir
        return _prompt_for_export_output_dir()

    return _prompt_for_export_output_dir(_default_export_dir(eml_path))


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


def _maybe_enrich_location(
    repo: ScheduleRepository,
    work_week_id: int,
    batch: _BatchPromptState,
) -> None:
    """Prompt to add full address when none is stored. Uses (Y/n/a); "a" = skip for rest."""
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
        _alias,
        full_address,
    ) = meta
    if full_address and full_address.strip():
        return

    if batch.enrich_location is not None:
        if batch.enrich_location != "y":
            return
    else:
        partial = f"{location_code} - {building_nickname}"
        choice = _read_yna_prompt(
            f"Location detected: {partial}\nWould you like to add full address details?",
            default="y",
        )
        if choice == "a":
            batch.enrich_location = "n"
            return
        if choice == "n":
            return

    console.print("Line 1: Venue (optional). Then address lines. Empty line to finish.")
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


def _maybe_offer_alias(
    repo: ScheduleRepository,
    work_week_id: int,
    batch: _BatchPromptState,
) -> None:
    """Prompt to set a location alias when one isn't configured yet. "a" = skip for rest."""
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

    if batch.offer_alias is not None:
        if batch.offer_alias != "y":
            return
    else:
        choice = _read_yna_prompt(
            f"Set an alias for {location_code} - {building_nickname}?",
            default="y",
        )
        if choice == "a":
            batch.offer_alias = "n"
            return
        if choice == "n":
            return
        batch.offer_alias = "y"

    new_alias = typer.prompt("Alias").strip()
    if not new_alias:
        return

    locations = repo.list_locations()
    loc = next(
        (row for row in locations if row[1] == location_code and row[2] == building_nickname),
        None,
    )
    if loc is not None:
        repo.set_location_alias(loc[0], new_alias)
        console.print(f"[green]Alias set:[/green] {new_alias}")


def _maybe_offer_export(
    repo: ScheduleRepository,
    work_week_id: int,
    eml_path: Path | None,
    batch: _BatchPromptState,
) -> None:
    """Offer ICS export when DB has data. Uses (Y/n/a); "a" = export all remaining."""
    if not repo.can_offer_export():
        return

    if batch.offer_export is not None:
        if batch.offer_export != "y":
            return
    else:
        choice = _read_yna_prompt("Export this schedule to .ics?", default="y")
        if choice == "a":
            batch.offer_export = "y"
        elif choice == "n":
            return
        else:
            pass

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
        if batch.set_employee_alias is not None:
            pass
        else:
            choice = _read_yna_prompt(
                f"Set employee alias for exports (example: {employee_display_name} -> francis)?",
                default="y",
            )
            if choice == "a":
                batch.set_employee_alias = "n"
            elif choice == "y":
                new_employee_alias = typer.prompt("Employee alias").strip()
                if new_employee_alias:
                    repo.set_employee_alias_by_hash(employee_hash, new_employee_alias)
                    console.print(f"[green]Employee alias set:[/green] {new_employee_alias}")

    output_dir = _confirm_export_output_dir(eml_path)
    if output_dir is None:
        return

    output_path = export_work_week_to_ics(
        repo=repo,
        work_week_id=work_week_id,
        timezone_name=TIMEZONE,
        output_dir=output_dir,
    )
    console.print(f"[green]ICS exported:[/green] {output_path}")


def _maybe_delete_source_eml_after_import(eml_path: Path) -> None:
    """Optional delete of source .eml (default no); do not log or display full path in logs."""
    if not eml_path.is_file():
        return
    raw = (
        typer.prompt(
            "Delete the imported .eml file from disk? (y/N)",
            default="n",
            show_default=False,
        )
        .strip()
        .lower()
    )
    if raw != "y":
        return
    try:
        eml_path.unlink()
        console.print("[green]Source .eml file deleted.[/green]")
    except OSError as exc:
        console.print(f"[red]Could not delete source file.[/red] {exc}")


def _run_eml_pipeline(
    eml_path: Path,
    batch: _BatchPromptState,
    *,
    content_fingerprint: str | None = None,
    track_ingest: bool = False,
    offer_source_delete: bool = False,
) -> None:
    """Ingest → normalize → validate → persist → display."""
    if not eml_path.exists():
        console.print(f"[red]File not found:[/red] {eml_path}")
        raise typer.Exit(1)

    if eml_path.suffix.lower() != ".eml":
        console.print(f"[red]Expected .eml file, got:[/red] {eml_path.suffix}")
        raise typer.Exit(1)

    if content_fingerprint is None and track_ingest:
        content_fingerprint = fingerprint_eml_file(eml_path)
    if track_ingest and content_fingerprint is not None:
        pre_db = get_database_path()
        pre_conn = init_db(str(pre_db))
        try:
            pre_repo = ScheduleRepository(pre_conn)
            if pre_repo.has_ingested_content_hash(content_fingerprint):
                console.print("[dim]Skipped (this file was already ingested by hash).[/dim]")
                return
        finally:
            pre_conn.close()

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
    try:
        repo = ScheduleRepository(conn)
        exists, is_identical, stored_ts = repo.check_existing_schedule(validated)

        if exists and is_identical:
            console.print("[dim]Schedule unchanged (identical).[/dim]")
            logger.info(
                "persistence skipped identical week",
                extra={
                    "stage": "persistence",
                    "employee_hash": validated.employee_hash,
                    "week_start": str(validated.week_start),
                    "status": "unchanged",
                },
            )
            return

        if exists and not is_identical and stored_ts is not None:
            incoming_ts = datetime.fromtimestamp(eml_path.stat().st_mtime, tz=UTC)
            existing_ts = _parse_work_week_timestamp(stored_ts)
            week_label = f"{validated.week_start} to {validated.week_end}"
            if incoming_ts <= existing_ts:
                console.print(
                    "[yellow]Skipping:[/yellow] incoming file for this work week is not newer than "
                    "the stored schedule "
                    f"({week_label})."
                )
                logger.info(
                    "persistence skipped older incoming week",
                    extra={
                        "stage": "persistence",
                        "employee_hash": validated.employee_hash,
                        "week_start": str(validated.week_start),
                        "status": "skipped_older",
                    },
                )
                return

            if batch.supersede_newer != "y":
                choice = _read_yna_prompt(
                    "A different schedule for this employee and work week already exists. "
                    f"The incoming file appears newer ({week_label}). Replace the stored week?",
                    default="y",
                )
                if choice == "a":
                    batch.supersede_newer = "y"
                elif choice == "n":
                    console.print("[dim]Kept existing schedule.[/dim]")
                    logger.info(
                        "persistence supersede declined",
                        extra={
                            "stage": "persistence",
                            "employee_hash": validated.employee_hash,
                            "week_start": str(validated.week_start),
                            "status": "supersede_declined",
                        },
                    )
                    return

        ww_id, was_updated, changed_row_indices, skipped_identical = repo.save_work_week(validated)
        if track_ingest and content_fingerprint and not skipped_identical:
            repo.record_ingested_content_hash(content_fingerprint, "ok")

        logger.info(
            "persistence complete",
            extra={
                "stage": "persistence",
                "employee_hash": validated.employee_hash,
                "week_start": str(validated.week_start),
                "status": (
                    "updated" if was_updated else "saved" if not skipped_identical else "unchanged"
                ),
            },
        )

        display_schedule(
            console,
            validated,
            changed_row_indices=changed_row_indices if was_updated else None,
        )
        if skipped_identical:
            console.print("[dim]Schedule unchanged (identical).[/dim]")
        elif was_updated:
            console.print("[green]Schedule updated (changes highlighted).[/green]")
        else:
            console.print("[green]Schedule saved successfully.[/green]")
        _maybe_enrich_location(repo, ww_id, batch)
        _maybe_offer_alias(repo, ww_id, batch)
        _maybe_offer_export(repo, ww_id, eml_path, batch)
        if offer_source_delete and not skipped_identical:
            _maybe_delete_source_eml_after_import(eml_path)
    finally:
        conn.close()


def _collect_eml_paths(input_paths: list[Path]) -> list[Path]:
    """Expand file/directory inputs into concrete .eml files."""
    discovered: list[Path] = []
    for input_path in input_paths:
        discovered.extend(discover_eml_files(input_path))
    return discovered


def _run_eml_inputs(input_paths: list[Path]) -> int:
    """Process discovered .eml files independently; return failure count."""
    try:
        discovered_paths = _collect_eml_paths(input_paths)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[red]{exc}[/red]")
        return 1

    if not discovered_paths:
        console.print("[yellow]No .eml files found in provided input path(s).[/yellow]")
        return 1

    failed = 0
    batch = _BatchPromptState()
    for eml_path in discovered_paths:
        try:
            _run_eml_pipeline(eml_path, batch)
        except typer.Exit as exc:
            if exc.exit_code in {None, 0}:
                continue
            failed += 1
            console.print(f"[red]Failed:[/red] {Path(eml_path).name}")
            logger.error(
                "eml pipeline failed",
                extra={
                    "stage": "cli",
                    "employee_hash": "",
                    "status": "error",
                    "error_code": "EML_PIPELINE_FAILED",
                    "source_ref": _path_fingerprint(eml_path),
                    "exit_code": exc.exit_code,
                },
            )
        except Exception:
            failed += 1
            console.print(f"[red]Failed:[/red] {Path(eml_path).name}")
            logger.exception(
                "unexpected eml pipeline failure",
                extra={
                    "stage": "cli",
                    "employee_hash": "",
                    "status": "error",
                    "error_code": "EML_PIPELINE_EXCEPTION",
                    "source_ref": _path_fingerprint(eml_path),
                },
            )
    return failed


def _run_inbox_only_scan() -> None:
    """Process direct-child .eml in the configured Inbox (hash dedupe in DB)."""
    inbox = get_inbox_path_for_app()
    try:
        inbox.mkdir(parents=True, exist_ok=True)
        eml_list = discover_eml_files(inbox)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[yellow]Inbox error:[/yellow] {exc}")
        return
    if not eml_list:
        console.print("[dim]Inbox: no .eml files.[/dim]")
        return
    failed = 0
    batch = _BatchPromptState()
    for eml_p in eml_list:
        try:
            _run_eml_pipeline(
                eml_p,
                batch,
                track_ingest=True,
                offer_source_delete=True,
            )
        except typer.Exit as exc:
            if exc.exit_code not in {None, 0}:
                failed += 1
        except Exception:
            failed += 1
    if failed:
        console.print(f"[yellow]{failed} file(s) in Inbox had errors.[/yellow]")


def _maybe_inbox_scan_on_flagless_start() -> None:
    """Optional one-shot Inbox scan when entering flagless mode."""
    if should_skip_inbox_because_dev_env():
        return
    cfg = load_user_config()
    if cfg and cfg.auto_scan_inbox_on_start:
        _run_inbox_only_scan()
        return
    raw = (
        typer.prompt("Scan Inbox for new .eml files? (y/N)", default="n", show_default=False)
        .strip()
        .lower()
    )
    if raw == "y":
        _run_inbox_only_scan()


def should_skip_inbox_because_dev_env() -> bool:
    """Inbox/Settings use app config; dev tests set DATABASE_PATH in the environment."""
    from qsr_ics.app_config import should_skip_first_run_wizard

    return should_skip_first_run_wizard()


def _run_main_menu() -> None:
    """Flagless menu: Locations, Employees, View schedule, Inbox, Settings, Quit."""
    _maybe_inbox_scan_on_flagless_start()
    while True:
        console.print("[bold]Management menu[/bold]")
        console.print("  [cyan]1[/cyan] Locations")
        console.print("  [cyan]2[/cyan] Employees")
        console.print("  [cyan]3[/cyan] View schedule")
        console.print("  [cyan]4[/cyan] Scan Inbox")
        console.print("  [cyan]5[/cyan] Settings")
        console.print("  [cyan]6[/cyan] Quit")
        try:
            choice = IntPrompt.ask(
                "Choice",
                default=6,
                console=console,
            )
        except (KeyboardInterrupt, EOFError):
            return
        if choice == 1:
            _run_locations_management()
        elif choice == 2:
            _run_employees_management()
        elif choice == 3:
            _run_interactive()
        elif choice == 4:
            if should_skip_inbox_because_dev_env():
                console.print("[dim]Inbox disabled: DATABASE_PATH is set (developer mode).[/dim]")
            else:
                _run_inbox_only_scan()
        elif choice == 5:
            run_settings_menu(console)
        elif choice == 6:
            return
        else:
            console.print("[yellow]Invalid choice.[/yellow]")


def _run_locations_management() -> None:
    """Show locations table; offer change alias, keep, or delete per location."""
    db_path = get_database_path()
    conn = init_db(str(db_path))
    try:
        repo = ScheduleRepository(conn)
        while True:
            locations = repo.list_locations()
            if not locations:
                console.print("[dim]No locations in database yet.[/dim]")
                return
            table = Table(title="Locations", show_lines=True)
            table.add_column("#", justify="right", style="cyan")
            table.add_column("ID", justify="right")
            table.add_column("Location")
            table.add_column("Alias")
            for num, (loc_id, code, building, alias) in enumerate(locations, 1):
                location_label = f"{code} - {building}"
                alias_cell = alias if alias else "[dim]—[/dim]"
                table.add_row(str(num), str(loc_id), location_label, alias_cell)
            console.print(table)
            try:
                choice = IntPrompt.ask(
                    "Select # (0 = back to menu)",
                    default=0,
                    console=console,
                )
            except (KeyboardInterrupt, EOFError):
                return
            if choice == 0:
                return
            if choice < 1 or choice > len(locations):
                console.print("[red]Invalid selection.[/red]")
                continue
            loc_row = locations[choice - 1]
            _loc_id, code, building, _alias = loc_row
            console.print("[bold]Actions:[/bold] 1 Change alias  2 Keep  3 Delete")
            try:
                action = IntPrompt.ask("Action", default=2, console=console)
            except (KeyboardInterrupt, EOFError):
                return
            if action == 1:
                new_alias = typer.prompt("Alias (empty to clear)", default="").strip()
                repo.set_location_alias(_loc_id, new_alias or None)
                console.print("[green]Alias updated.[/green]")
            elif action == 2:
                pass
            elif action == 3:
                repo.delete_location(_loc_id)
                console.print(f"[green]Location {code} - {building} deleted.[/green]")
            else:
                console.print("[yellow]Invalid action.[/yellow]")
    finally:
        conn.close()


def _run_employees_management() -> None:
    """Show employees table; offer change alias, keep, or delete per employee."""
    db_path = get_database_path()
    conn = init_db(str(db_path))
    try:
        repo = ScheduleRepository(conn)
        while True:
            employees = repo.list_employees_with_alias()
            if not employees:
                console.print("[dim]No employees in database yet.[/dim]")
                return
            table = Table(title="Employees", show_lines=True)
            table.add_column("#", justify="right", style="cyan")
            table.add_column("ID", justify="right")
            table.add_column("Employee name")
            table.add_column("Alias")
            for num, (emp_id, name, alias) in enumerate(employees, 1):
                alias_cell = alias if alias else "[dim]—[/dim]"
                table.add_row(str(num), str(emp_id), name, alias_cell)
            console.print(table)
            try:
                choice = IntPrompt.ask(
                    "Select # (0 = back to menu)",
                    default=0,
                    console=console,
                )
            except (KeyboardInterrupt, EOFError):
                return
            if choice == 0:
                return
            if choice < 1 or choice > len(employees):
                console.print("[red]Invalid selection.[/red]")
                continue
            emp_row = employees[choice - 1]
            _emp_id, name, _alias = emp_row
            console.print("[bold]Actions:[/bold] 1 Change alias  2 Keep  3 Delete")
            try:
                action = IntPrompt.ask("Action", default=2, console=console)
            except (KeyboardInterrupt, EOFError):
                return
            if action == 1:
                new_alias = typer.prompt("Alias (empty to clear)", default="").strip()
                emp_list = repo.list_employees()
                emp_match = next((e for e in emp_list if e[0] == _emp_id), None)
                if emp_match:
                    _eid, _ename, emp_hash = emp_match
                    repo.set_employee_alias_by_hash(emp_hash, new_alias or None)
                    console.print("[green]Alias updated.[/green]")
            elif action == 2:
                pass
            elif action == 3:
                repo.delete_employee(_emp_id)
                console.print(f"[green]Employee {name} deleted.[/green]")
            else:
                console.print("[yellow]Invalid action.[/yellow]")
    finally:
        conn.close()


def _run_interactive() -> None:
    """View schedule: list employees, prompt, display schedule from DB."""
    db_path = get_database_path()
    conn = init_db(str(db_path))
    try:
        repo = ScheduleRepository(conn)

        employees = repo.list_employees()
        if not employees:
            console.print("[dim]No employees or schedules in database yet.[/dim]")
            console.print("  Add schedule data with: python -m qsr_ics --eml path/to/file.eml")
            return

        emp_id = display_employee_list(console, employees)
        if emp_id is None:
            return

        weeks = repo.get_work_weeks_for_employee(emp_id)
        if not weeks:
            console.print("[dim]No work weeks found for this employee.[/dim]")
            return

        ww_id = display_employee_weeks(console, weeks)
        if ww_id is None:
            return

        shifts = repo.get_shifts_for_work_week(ww_id)
        emp_name = next((name for eid, name, _h in employees if eid == emp_id), "")
        week_row = next((w for w in weeks if w[0] == ww_id), None)
        week_label = f"{week_row[1]} to {week_row[2]}" if week_row else ""

        display_shifts_from_db(console, shifts, emp_name, week_label)
        batch = _BatchPromptState()
        _maybe_enrich_location(repo, ww_id, batch)
        _maybe_offer_alias(repo, ww_id, batch)
        _maybe_offer_export(repo, ww_id, None, batch)
    finally:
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


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    eml: typing.Annotated[
        str | None,
        typer.Option(
            "--eml",
            "-e",
            help="Path to a .eml file or a directory containing .eml files.",
        ),
    ] = None,
) -> None:
    """Run qsr_ics: interactive (list employees, view schedule) or ingest --eml."""
    run_first_run_wizard_if_needed(console)
    setup_logging()
    _run_startup_retention_cleanup()

    if ctx.invoked_subcommand is not None:
        return

    try:
        if eml is not None:
            input_paths = [*(Path(token) for token in eml.split(_MULTI_EML_SEPARATOR))]
            failed_count = _run_eml_inputs(input_paths)
            raise typer.Exit(1 if failed_count > 0 else 0)

        if ctx.args:
            console.print("[red]Unexpected arguments. Use --eml <path> [more .eml paths].[/red]")
            raise typer.Exit(2)

        _run_main_menu()
        raise typer.Exit(0)
    except KeyboardInterrupt:
        console.print("[yellow]Operation cancelled by user.[/yellow]")
        raise typer.Exit(130)


if __name__ == "__main__":
    app()
