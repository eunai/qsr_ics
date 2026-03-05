"""Input discovery for .eml ingestion paths."""

from __future__ import annotations

from pathlib import Path


def discover_eml_files(input_path: Path) -> list[Path]:
    """Return .eml files for a file or directory input path.

    - File input: must be a `.eml` file, returned as a single-item list.
    - Directory input: returns direct child `.eml` files, sorted by name.
    - Non-`.eml` files inside a directory are ignored.
    """
    if input_path.is_file():
        if input_path.suffix.lower() != ".eml":
            raise ValueError(f"Expected .eml file, got: {input_path.suffix}")
        return [input_path]

    if input_path.is_dir():
        eml_files = [
            child
            for child in input_path.iterdir()
            if child.is_file() and child.suffix.lower() == ".eml"
        ]
        return sorted(eml_files, key=lambda p: p.name.lower())

    raise FileNotFoundError(f"Path not found: {input_path}")
