"""First-run bootstrap: app root, ~/.qsr_ics/app.json, and standard subfolders."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from qsr_ics.app_config import (
    AppUserConfig,
    ensure_app_root_tree,
    get_effective_app_root,
    load_user_config,
    maybe_write_readme,
    save_user_config,
    should_skip_first_run_wizard,
)
from qsr_ics.paths_bootstrap import default_app_root


def _read_yn(prompt_message: str, default: str = "y") -> str:
    raw: str = (
        typer.prompt(
            prompt_message + " (Y/n)",
            default=default,
            show_default=False,
        )
        .strip()
        .lower()
    )
    if not raw:
        return default
    return raw[0] if raw[0] in {"y", "n"} else default


def run_first_run_wizard_if_needed(console: Console) -> None:
    """Interactive first-time setup: skip when DATABASE_PATH is set in the environment.

    Creates ~/.qsr_ics/app.json and the app root directory tree.
    """
    if should_skip_first_run_wizard():
        return

    existing = load_user_config()
    if existing is not None and existing.first_run_completed:
        ensure_app_root_tree(get_effective_app_root())
        return

    default_root = default_app_root()
    console.print(
        f"[bold]qsr_ics setup[/bold]\n"
        f"Default data folder (database, logs, Inbox, export): [cyan]{default_root}[/cyan]"
    )
    choice = _read_yn("Use this default folder?", default="y")
    if choice == "n":
        custom = typer.prompt("Enter full path for your QSR data folder", default="").strip()
        if not custom:
            console.print("[yellow]No path given; using default.[/yellow]")
            root = default_root
        else:
            root = Path(custom).expanduser().resolve()
    else:
        root = default_root

    try:
        ensure_app_root_tree(root)
        maybe_write_readme(root)
    except OSError as exc:
        console.print(f"[red]Could not create data folders:[/red] {exc}")
        raise typer.Exit(2) from exc

    save_user_config(
        AppUserConfig(
            app_root=str(root),
            first_run_completed=True,
            auto_scan_inbox_on_start=False,
        )
    )
    console.print("[green]Setup complete. You can change this path later in Settings.[/green]")
