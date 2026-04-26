"""Flagless Settings: app root, relocation, and Inbox options."""

from __future__ import annotations

import shutil
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from qsr_ics.app_config import (
    AppUserConfig,
    ensure_app_root_tree,
    get_effective_app_root,
    get_inbox_path_for_app,
    load_user_config,
    maybe_write_readme,
    relocate_app_data,
    save_user_config,
    should_skip_first_run_wizard,
)


def _read_yn(prompt: str, default: str = "n") -> str:
    raw = typer.prompt(prompt + " (Y/n)", default=default, show_default=False).strip().lower()
    if not raw:
        return default
    return raw[0] if raw[0] in {"y", "n"} else default


def _read_choice(prompt: str, choices: str, default: str) -> str:
    line = typer.prompt(f"{prompt} {choices}", default=default, show_default=False)
    raw = str(line).strip().lower()
    return raw[:1] if raw else default[:1]


def run_settings_menu(console: Console) -> None:
    """Interactively view and change app data location and Inbox options."""
    if should_skip_first_run_wizard():
        console.print(
            "[yellow]DATABASE_PATH is set in the environment; "
            "app-root Settings are not applied (developer mode).[/yellow]"
        )
        return
    while True:
        ar = get_effective_app_root()
        cfg = load_user_config() or AppUserConfig(app_root=str(ar))
        inbox = get_inbox_path_for_app()
        table = Table(title="Settings", show_lines=True)
        table.add_column("Setting", style="bold")
        table.add_column("Value")
        table.add_row("App root (data, logs, export, Inbox)", str(ar))
        table.add_row("Inbox path", str(inbox))
        table.add_row("Auto scan Inbox on start", "yes" if cfg.auto_scan_inbox_on_start else "no")
        console.print(table)
        console.print("  [cyan]1[/cyan]  Change data folder (app root)…")
        console.print("  [cyan]2[/cyan]  Toggle auto-scan Inbox on start")
        console.print("  [cyan]3[/cyan]  Set Inbox subfolder (relative to app root)")
        console.print("  [cyan]0[/cyan]  Back")
        try:
            choice = int(
                str(typer.prompt("Choice", default=0, show_default=False)).strip() or "0"
            )
        except ValueError:
            continue
        if choice == 0:
            return
        if choice == 1:
            _change_app_root_interactive(console, cfg)
        elif choice == 2:
            ncfg = load_user_config() or AppUserConfig(app_root=str(get_effective_app_root()))
            ncfg.auto_scan_inbox_on_start = not ncfg.auto_scan_inbox_on_start
            save_user_config(ncfg)
            console.print("[green]Setting saved.[/green]")
        elif choice == 3:
            ncfg = load_user_config() or AppUserConfig(app_root=str(get_effective_app_root()))
            sub = typer.prompt(
                "Inbox subfolder (relative; default Inbox)", default=ncfg.inbox_path_relative
            ).strip()
            if not sub:
                sub = "Inbox"
            ncfg.inbox_path_relative = sub
            (get_effective_app_root() / sub).mkdir(parents=True, exist_ok=True)
            save_user_config(ncfg)
            console.print("[green]Inbox path updated.[/green]")
        else:
            console.print("[yellow]Invalid choice.[/yellow]")


def _change_app_root_interactive(console: Console, _cfg: AppUserConfig) -> None:
    old = get_effective_app_root()
    new_raw = typer.prompt("New app root (full path)", default=str(old)).strip()
    if not new_raw:
        return
    new_root = Path(new_raw).expanduser().resolve()
    if new_root == old:
        console.print("[dim]Same path.[/dim]")
        return
    if new_root.is_dir() and (new_root / "data").is_dir() is False:
        has_other = any(new_root.iterdir()) if new_root.exists() else False
        if has_other:
            ok = _read_yn("Target is not empty. Continue anyway? (y/N)", "n")
            if ok != "y":
                return
    mode = _read_choice(
        "What should happen to the old folder’s qsr_ics data?",
        "[m]ove  [a]rchive  [d]elete  [i]gnore  [c]ancel",
        "c",
    )
    if mode == "c" or not mode:
        return
    if mode not in ("m", "a", "d", "i"):
        console.print("[red]Invalid choice.[/red]")
        return
    if mode == "d":
        ok = _read_yn("This deletes qsr_ics subfolders under the old path. Proceed?", "n")
        if ok != "y":
            return
    action = {"m": "move", "a": "archive", "d": "delete", "i": "ignore"}[mode]
    try:
        if action != "ignore":
            relocate_app_data(old, new_root, action)
    except (OSError, FileExistsError) as exc:
        console.print(f"[red]Relocate failed: {exc}[/red]")
        return
    if action == "ignore":
        console.print(
            "[yellow]Old data is left. A new database is created under the new app root.[/yellow]"
        )
    install_path_q = "Under an app install or project tree? (uninstall may not remove it)"
    if _read_yn(install_path_q, "n") == "y":
        warn = "[yellow]If you uninstall, confirm you do not need app data in that path.[/yellow]"
        console.print(warn)
    wcfg = load_user_config() or AppUserConfig(app_root=str(new_root))
    wcfg.app_root = str(new_root)
    wcfg.first_run_completed = True
    try:
        ensure_app_root_tree(new_root)
        maybe_write_readme(new_root)
    except OSError as exc:
        console.print(f"[red]Could not create folders: {exc}[/red]")
        return
    save_user_config(wcfg)
    st = (new_root / "data" / "export_output_dir.txt") if (new_root / "data").exists() else None
    if st and st.is_file() and (old / "data" / "export_output_dir.txt").is_file() and action == "m":
        try:
            shutil.copy2((old / "data" / "export_output_dir.txt"), st)
        except OSError:
            pass
    msg = (
        f"[green]App root is now {new_root}.[/green] "
        "[yellow]Restart the app to use the new database path.[/yellow]"
    )
    console.print(msg)
