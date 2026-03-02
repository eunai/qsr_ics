"""Tests for CLI entrypoint."""

from pathlib import Path

from typer.testing import CliRunner

from qsr_ics.cli import app

runner = CliRunner()


def test_cli_help() -> None:
    """--help exits 0 and shows usage."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "qsr_ics" in result.output
    assert ".eml" in result.output or "eml" in result.output.lower()


def test_cli_run_flagless() -> None:
    """Running with no args exits 0 (no data message when DB is empty)."""
    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert "employee" in result.output.lower() or "schedule" in result.output.lower()


def test_cli_run_with_eml_file_not_found(tmp_path: Path) -> None:
    """Running with --eml on a non-existent file exits 1 with error message."""
    eml = tmp_path / "nonexistent.eml"
    result = runner.invoke(app, ["--eml", str(eml)])
    assert result.exit_code == 1
    assert "not found" in result.output.lower() or "File not found" in result.output


def test_cli_run_with_eml_wrong_extension(tmp_path: Path) -> None:
    """Running with --eml on a non-.eml file exits 1."""
    txt = tmp_path / "data.txt"
    txt.write_text("not an eml")
    result = runner.invoke(app, ["--eml", str(txt)])
    assert result.exit_code == 1
    assert ".eml" in result.output


def test_cli_run_with_valid_eml() -> None:
    """Running with --eml on a valid fixture EML exits 0 and confirms save."""
    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    result = runner.invoke(app, ["--eml", str(eml_path)])
    assert result.exit_code == 0
    assert "saved" in result.output.lower() or "Schedule" in result.output
