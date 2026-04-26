"""Tests for .eml file fingerprinting (ingestion)."""

import hashlib
from pathlib import Path

from qsr_ics.ingestion.fingerprint import fingerprint_eml_file


def test_fingerprint_eml_file_matches_sha256_of_bytes(tmp_path: Path) -> None:
    p = tmp_path / "s.eml"
    body = b"test-bytes"
    p.write_bytes(body)
    expect = hashlib.sha256(body).hexdigest()
    assert fingerprint_eml_file(p) == expect
