"""Load and expose configuration from environment (.env)."""

import logging
import os
import tempfile
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_cfg_logger = logging.getLogger("qsr_ics.config")


def _env_nonempty_str(key: str) -> str | None:
    """Return stripped env var value, or None if missing/blank."""
    raw = (os.environ.get(key) or "").strip()
    return raw or None


def _default_timezone() -> str:
    """Return system local timezone key when available.

    On Windows the stdlib tzinfo often lacks an IANA ``key`` attribute,
    so we fall back to UTC and warn the user to set TIMEZONE in ``.env``.
    """
    try:
        local_tz = datetime.now().astimezone().tzinfo
        key = getattr(local_tz, "key", None)
        if isinstance(key, str) and key:
            return key
    except Exception:  # noqa: BLE001
        pass

    _cfg_logger.warning(
        "Could not detect system IANA timezone; defaulting to UTC. "
        "Set TIMEZONE in .env for correct ICS export times."
    )
    return "UTC"


# Required variables (with defaults where allowed by spec)
TIMEZONE: str = os.getenv("TIMEZONE") or _default_timezone()
DATABASE_PATH: str = os.getenv("DATABASE_PATH", "./data/qsr_ics.db")
LOG_DIR: str = os.getenv("LOG_DIR", "./logs")
RETENTION_DAYS_SCHEDULE: int = int(os.getenv("RETENTION_DAYS_SCHEDULE", "90"))
RETENTION_DAYS_LOGS: int = int(os.getenv("RETENTION_DAYS_LOGS", "30"))


def get_log_dir_path() -> Path:
    """Return ``LOG_DIR`` as a Path; create the directory if needed.

    If the ``LOG_DIR`` **environment** variable is set and non-empty, use it.
    Otherwise (default layout) use ``<app_root>/logs`` from ``app_config``.
    """
    raw = _env_nonempty_str("LOG_DIR")
    if raw is not None:
        path = Path(raw)
    else:
        from qsr_ics.app_config import get_effective_app_root

        path = get_effective_app_root() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_database_path() -> Path:
    """Return the SQLite path; ensure the parent directory exists.

    If the ``DATABASE_PATH`` **environment** variable is set and non-empty, use it
    (tests, CI, and developer ``.env``). Otherwise use ``<app_root>/data/qsr_ics.db``.
    The module constant ``DATABASE_PATH`` is a legacy default for display only; it
    does not override the app root layout.
    """
    raw = _env_nonempty_str("DATABASE_PATH")
    if raw is not None:
        path = Path(raw)
    else:
        from qsr_ics.app_config import get_effective_app_root

        path = get_effective_app_root() / "data" / "qsr_ics.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


_EXPORT_DIR_FILENAME = "export_output_dir.txt"


def _is_system_temp_path(path: Path) -> bool:
    """Return True if path is under the system temp directory (e.g. AppData/Local/Temp, /tmp)."""
    try:
        resolved = path.resolve()
        temp_dir = Path(tempfile.gettempdir()).resolve()
        return temp_dir in resolved.parents or resolved == temp_dir
    except (OSError, RuntimeError):
        return False


def _export_dir_state_path() -> Path:
    """Path to the file storing the last-used export output directory."""
    return get_database_path().parent / _EXPORT_DIR_FILENAME


def get_export_output_dir() -> Path | None:
    """Return the stored export output directory if it exists and is valid; else None.

    Stored paths under the system temp directory are treated as invalid (return None)
    and the state file is cleared so the CLI uses the computed default.
    """
    state_path = _export_dir_state_path()
    if not state_path.is_file():
        return None
    try:
        raw = state_path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not raw:
        return None
    path = Path(raw)
    if _is_system_temp_path(path):
        try:
            state_path.write_text("", encoding="utf-8")
        except OSError:
            pass
        return None
    if path.is_dir():
        return path
    try:
        path.mkdir(parents=True, exist_ok=True)
        return path
    except OSError:
        return None


def set_export_output_dir(path: Path) -> None:
    """Persist the export output directory for future runs.

    Paths under the system temp directory are not persisted.
    """
    if _is_system_temp_path(path):
        return
    state_path = _export_dir_state_path()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(str(path.resolve()), encoding="utf-8")
