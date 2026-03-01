"""CLI entrypoint: Typer + Rich. Phase 01 only. No business logic in CLI (project_spec §5)."""

import typing
from pathlib import Path

import typer
from rich.console import Console

from qsr_ics.logging_config import setup_logging

app = typer.Typer(
    name="qsr_ics",
    help="QSR schedule .eml → weekly .ics calendar files.",
    add_completion=False,
)
console = Console()


@app.callback(invoke_without_command=True)  # type: ignore[untyped-decorator]
def main(
    ctx: typer.Context,
    eml: typing.Annotated[
        Path | None,
        typer.Option("--eml", "-e", help="Path to an .eml schedule file."),
    ] = None,
) -> None:
    """Run qsr_ics: interactive (list employees, view schedule, export ICS) or ingest --eml."""
    setup_logging()

    if ctx.invoked_subcommand is not None:
        return

    if eml is not None:
        # Phase 02+: parse, normalize, validate, persist, display, export
        console.print("[yellow]EML ingestion will be implemented in Phase 02.[/yellow]")
        console.print(f"  File: {eml}")
        raise typer.Exit(0)

    # Flagless: show employee list, prompt selection, display schedule, offer ICS export
    # Phase 02+: list from DB; Phase 01: placeholder
    console.print("[dim]No employees or schedules in database yet.[/dim]")
    console.print("  Add schedule data with: python -m qsr_ics --eml path/to/file.eml")
    raise typer.Exit(0)


if __name__ == "__main__":
    app()
