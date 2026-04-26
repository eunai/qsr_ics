"""Default app root: user Documents / QSR Schedules (all platforms)."""

from __future__ import annotations

from pathlib import Path


def default_app_root() -> Path:
    """Return the default QSR data root under the current user's Documents folder."""
    return Path.home() / "Documents" / "QSR Schedules"
