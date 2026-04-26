"""App-owned user configuration (Option A), stored outside the repository."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from qsr_ics.paths_bootstrap import default_app_root

_USER_CONFIG_DIR = Path.home() / ".qsr_ics"
_CONFIG_FILENAME = "app.json"
_DEFAULT_INBOX_REL = "Inbox"


@dataclass
class AppUserConfig:
    """Persisted in ~/.qsr_ics/app.json (not inside app_root)."""

    app_root: str
    first_run_completed: bool = True
    inbox_path_relative: str = _DEFAULT_INBOX_REL
    auto_scan_inbox_on_start: bool = False
    # Reserved for future use; ignored if unset
    install_folder_warning_acknowledged: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppUserConfig:
        return cls(
            app_root=str(data["app_root"]),
            first_run_completed=bool(data.get("first_run_completed", True)),
            inbox_path_relative=str(data.get("inbox_path_relative", _DEFAULT_INBOX_REL)),
            auto_scan_inbox_on_start=bool(data.get("auto_scan_inbox_on_start", False)),
            install_folder_warning_acknowledged=bool(
                data.get("install_folder_warning_acknowledged", False)
            ),
        )


def _user_config_path() -> Path:
    return _USER_CONFIG_DIR / _CONFIG_FILENAME


def _env_app_root() -> Path | None:
    raw = (os.getenv("APP_ROOT") or os.getenv("QSR_APP_ROOT") or "").strip()
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def config_file_path() -> Path:
    """Path to the global app config file (under ~/.qsr_ics)."""
    return _user_config_path()


def load_user_config() -> AppUserConfig | None:
    """Load ~/.qsr_ics/app.json if it exists and is valid."""
    path = _user_config_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(data, dict) or "app_root" not in data:
        return None
    try:
        return AppUserConfig.from_dict(data)
    except (KeyError, TypeError, ValueError):
        return None


def save_user_config(cfg: AppUserConfig) -> None:
    """Write app config; creates ~/.qsr_ics if needed."""
    _USER_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    path = _user_config_path()
    path.write_text(
        json.dumps(cfg.to_dict(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def get_effective_app_root() -> Path:
    """Resolve the active app root: ``APP_ROOT``, saved config, or default Documents path."""
    env = _env_app_root()
    if env is not None:
        return env
    saved = load_user_config()
    if saved is not None and saved.app_root:
        return Path(saved.app_root).expanduser().resolve()
    return default_app_root().resolve()


def get_inbox_path_for_app() -> Path:
    """Inbox directory for .eml scan (direct children only, per ingestion contract)."""
    base = get_effective_app_root()
    cfg = load_user_config()
    rel = cfg.inbox_path_relative if cfg else _DEFAULT_INBOX_REL
    return (base / rel).resolve()


def ensure_app_root_tree(app_root: Path) -> None:
    """Create standard subfolders under app root (idempotent)."""
    for sub in ("data", "export", "logs", _DEFAULT_INBOX_REL, "config"):
        (app_root / sub).mkdir(parents=True, exist_ok=True)


def maybe_write_readme(app_root: Path) -> None:
    """Optional README in app root; non-secret."""
    readme = app_root / "README.txt"
    if readme.is_file():
        return
    text = (
        "QSR Schedules (qsr_ics) app root\n"
        "--------------------------------\n"
        "- data/     SQLite database and export path state (see spec)\n"
        "- export/   default weekly .ics output root\n"
        "- logs/     JSONL application logs (if LOG_DIR not overridden in .env)\n"
        "- Inbox/    place .eml files here; use flagless 'Scan Inbox' or --eml to ingest\n"
        "  .eml files are read in place; they are not copied into this tree.\n"
    )
    try:
        readme.write_text(text, encoding="utf-8")
    except OSError:
        pass


def should_skip_first_run_wizard() -> bool:
    """If DATABASE_PATH (or full dev override) is set, skip the app-root first-run flow."""
    return bool((os.getenv("DATABASE_PATH") or "").strip())


def owned_app_subdirs() -> tuple[str, ...]:
    """Subdirectory names that belong to qsr_ics under app_root (for move/relocate)."""
    return ("data", "export", "logs", "Inbox", "config")


def relocate_app_data(
    old_root: Path,
    new_root: Path,
    mode: str,
) -> None:
    """Handle old data when changing app root (move, archive, delete, or ignore)."""
    if mode == "ignore":
        return
    if mode == "delete":
        for name in owned_app_subdirs():
            p = old_root / name
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            elif p.is_file():
                try:
                    p.unlink()
                except OSError:
                    pass
        return
    if mode == "archive":
        if old_root.exists() and old_root != new_root:
            from datetime import date

            stamp = date.today().isoformat()
            target = old_root.parent / f"{old_root.name} (archived {stamp})"
            if not target.exists():
                old_root.rename(target)
        return
    if mode == "move":
        new_root.mkdir(parents=True, exist_ok=True)
        for name in owned_app_subdirs():
            src = old_root / name
            if not src.exists():
                continue
            dest = new_root / name
            if dest.exists():
                raise FileExistsError(f"Cannot move {name!r}: destination already exists: {dest}")
            shutil.move(str(src), str(dest))
        return
    raise ValueError(f"Unknown relocate mode: {mode!r}")
