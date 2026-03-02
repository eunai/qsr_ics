"""Load and expose configuration from environment (.env)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Required variables (with defaults where allowed by spec)
TIMEZONE: str = os.getenv("TIMEZONE", "America/Los_Angeles")
DATABASE_PATH: str = os.getenv("DATABASE_PATH", "./data/qsr_ics.db")
LOG_DIR: str = os.getenv("LOG_DIR", "./logs")
RETENTION_DAYS_SCHEDULE: int = int(os.getenv("RETENTION_DAYS_SCHEDULE", "90"))
RETENTION_DAYS_LOGS: int = int(os.getenv("RETENTION_DAYS_LOGS", "30"))


def get_log_dir_path() -> Path:
    """Return LOG_DIR as a Path; ensure it exists for logging."""
    path = Path(LOG_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_database_path() -> Path:
    """Return DATABASE_PATH as a Path; ensure parent directory exists."""
    path = Path(DATABASE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
