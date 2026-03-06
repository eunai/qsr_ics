"""Configure application logging with JSON output to logs/YYYY-MM-DD.jsonl."""

import logging
from datetime import datetime

from pythonjsonlogger import jsonlogger

from qsr_ics.config import get_log_dir_path


def setup_logging() -> None:
    """Configure logger qsr_ics: JSON formatter, file to LOG_DIR/YYYY-MM-DD.jsonl. Idempotent."""
    log_dir = get_log_dir_path()
    today = datetime.now().strftime("%Y-%m-%d")
    log_file = log_dir / f"{today}.jsonl"

    formatter = jsonlogger.JsonFormatter(  # type: ignore[attr-defined]
        "%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    handler = logging.FileHandler(log_file, encoding="utf-8")
    handler.setFormatter(formatter)

    root = logging.getLogger("qsr_ics")
    root.setLevel(logging.INFO)
    root.propagate = False
    if not root.handlers:
        root.addHandler(handler)
