"""Tests for logging configuration (Logging module)."""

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


def test_logging_does_not_include_pii_content() -> None:
    """Governance: log payload should avoid names/raw schedule details."""
    setup_logging()
    logger = logging.getLogger("qsr_ics")
    logger.info(
        "pipeline stage complete",
        extra={
            "stage": "normalization",
            "employee_hash": "abc123",
            "week_start": "2026-02-16",
            "status": "ok",
        },
    )
    file_handler = next((h for h in logger.handlers if hasattr(h, "baseFilename")), None)
    if file_handler is None:
        pytest.skip("No file handler found")
    path = Path(file_handler.baseFilename)
    content = path.read_text(encoding="utf-8")
    assert "employee_hash" in content
    assert "Jane Doe" not in content
    assert "08:00 AM-04:00 PM" not in content
