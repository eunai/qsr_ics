"""Unit tests for ingestion input discovery."""

from pathlib import Path

import pytest

from qsr_ics.ingestion import discover_eml_files


def test_discover_eml_files_returns_single_file(tmp_path: Path) -> None:
    eml_path = tmp_path / "schedule.eml"
    eml_path.write_text("", encoding="utf-8")

    assert discover_eml_files(eml_path) == [eml_path]


def test_discover_eml_files_raises_on_non_eml_file(tmp_path: Path) -> None:
    txt_path = tmp_path / "schedule.txt"
    txt_path.write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="Expected \\.eml file"):
        discover_eml_files(txt_path)


def test_discover_eml_files_filters_and_sorts_directory(tmp_path: Path) -> None:
    eml_dir = tmp_path / "inbox"
    eml_dir.mkdir(parents=True, exist_ok=True)
    b_file = eml_dir / "b_schedule.eml"
    a_file = eml_dir / "A_schedule.eml"
    other_file = eml_dir / "notes.md"
    b_file.write_text("", encoding="utf-8")
    a_file.write_text("", encoding="utf-8")
    other_file.write_text("", encoding="utf-8")

    assert discover_eml_files(eml_dir) == [a_file, b_file]
