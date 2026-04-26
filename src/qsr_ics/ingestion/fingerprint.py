"""SHA-256 of raw .eml bytes (Inbox scan dedupe; do not log contents)."""

from __future__ import annotations

import hashlib
from pathlib import Path


def fingerprint_eml_file(path: Path) -> str:
    """Return hex SHA-256 of the file body (entire .eml file bytes)."""
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()
