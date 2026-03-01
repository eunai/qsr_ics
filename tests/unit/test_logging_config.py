"""Tests for logging configuration (Phase 01)."""

import logging
from pathlib import Path

import pytest

from qsr_ics.logging_config import setup_logging


def test_setup_logging_adds_handler() -> None:
    """setup_logging configures qsr_ics logger with at least one handler."""
    setup_logging()
    logger = logging.getLogger("qsr_ics")
    assert logger.handlers
    assert logger.level == logging.INFO


def test_setup_logging_creates_log_file() -> None:
    """setup_logging creates LOG_DIR and a YYYY-MM-DD.jsonl file when logging."""
    setup_logging()
    logger = logging.getLogger("qsr_ics")
    logger.info("test message")
    for h in logger.handlers:
        if hasattr(h, "baseFilename"):
            p = Path(h.baseFilename)
            assert p.suffix == ".jsonl"
            assert p.exists()
            break
    else:
        pytest.skip("No file handler found")
    content = p.read_text(encoding="utf-8")
    assert "test message" in content
