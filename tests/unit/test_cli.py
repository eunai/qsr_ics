"""Tests for CLI entrypoint (Phase 01)."""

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
    """Running with no args exits 0 (placeholder message when no data)."""
    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert "employee" in result.output.lower() or "schedule" in result.output.lower()


def test_cli_run_with_eml(tmp_path: Path) -> None:
    """Running with --eml path exits 0 and mentions Phase 02 placeholder."""
    eml = tmp_path / "dummy.eml"
    result = runner.invoke(app, ["--eml", str(eml)])
    assert result.exit_code == 0
    assert "Phase 02" in result.output or "EML" in result.output
