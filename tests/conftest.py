"""Pytest configuration and shared fixtures."""

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolate_log_dir(tmp_path: Path) -> None:
    """Use a temp directory for LOG_DIR so tests don't write to ./logs."""
    os.environ["LOG_DIR"] = str(tmp_path / "logs")
