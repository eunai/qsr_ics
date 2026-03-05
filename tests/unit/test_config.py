"""Tests for config loader (Phase 01)."""

import typing
from pathlib import Path

from qsr_ics import config


def test_config_has_expected_attrs() -> None:
    """Config module exposes TIMEZONE, DATABASE_PATH, LOG_DIR, retention days."""
    assert hasattr(config, "TIMEZONE")
    assert hasattr(config, "DATABASE_PATH")
    assert hasattr(config, "LOG_DIR")
    assert hasattr(config, "RETENTION_DAYS_SCHEDULE")
    assert hasattr(config, "RETENTION_DAYS_LOGS")


def test_config_timezone_default() -> None:
    """TIMEZONE is a non-empty string."""
    assert isinstance(config.TIMEZONE, str)
    assert len(config.TIMEZONE) > 0


def test_config_retention_ints() -> None:
    """Retention days are positive integers."""
    assert isinstance(config.RETENTION_DAYS_SCHEDULE, int)
    assert isinstance(config.RETENTION_DAYS_LOGS, int)
    assert config.RETENTION_DAYS_SCHEDULE > 0
    assert config.RETENTION_DAYS_LOGS > 0


def test_get_log_dir_path_creates_dir(tmp_path: Path) -> None:
    """get_log_dir_path returns Path and creates directory."""
    import qsr_ics.config as config_module

    config_module.LOG_DIR = str(tmp_path / "logs")
    from qsr_ics.config import get_log_dir_path

    path = get_log_dir_path()
    assert path.exists()
    assert path.is_dir()


def test_main_module_importable() -> None:
    """__main__.py imports app from cli."""
    import qsr_ics.__main__ as main_mod

    assert hasattr(main_mod, "app")


def test_get_export_output_dir_none_when_no_file(monkeypatch: typing.Any, tmp_path: Path) -> None:
    """get_export_output_dir returns None when state file does not exist."""
    import qsr_ics.config as config_module

    monkeypatch.setattr(config_module, "DATABASE_PATH", str(tmp_path / "db" / "qsr.db"))
    from qsr_ics.config import get_export_output_dir

    assert get_export_output_dir() is None


def test_set_and_get_export_output_dir(monkeypatch: typing.Any, tmp_path: Path) -> None:
    """set_export_output_dir persists path; get_export_output_dir returns it when valid."""
    import qsr_ics.config as config_module

    db_dir = tmp_path / "data"
    db_dir.mkdir(parents=True)
    monkeypatch.setattr(config_module, "DATABASE_PATH", str(db_dir / "qsr.db"))
    from qsr_ics.config import get_export_output_dir, set_export_output_dir

    export_dir = tmp_path / "export"
    export_dir.mkdir(parents=True)
    set_export_output_dir(export_dir)
    assert get_export_output_dir() == export_dir.resolve()


def test_get_export_output_dir_creates_missing_dir(monkeypatch: typing.Any, tmp_path: Path) -> None:
    """get_export_output_dir creates and returns path when stored path does not exist yet."""
    import qsr_ics.config as config_module

    db_dir = tmp_path / "data"
    db_dir.mkdir(parents=True)
    monkeypatch.setattr(config_module, "DATABASE_PATH", str(db_dir / "qsr.db"))
    from qsr_ics.config import get_export_output_dir, set_export_output_dir

    new_export = tmp_path / "new_export_dir"
    set_export_output_dir(new_export)
    assert not new_export.exists()
    got = get_export_output_dir()
    assert got is not None
    assert got == new_export.resolve()
    assert got.is_dir()


def test_get_export_output_dir_returns_none_for_empty_stored_path(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    """get_export_output_dir returns None when state file contains only whitespace."""
    import qsr_ics.config as config_module

    db_dir = tmp_path / "data"
    db_dir.mkdir(parents=True)
    state_file = db_dir / "export_output_dir.txt"
    state_file.write_text("   \n", encoding="utf-8")
    monkeypatch.setattr(config_module, "DATABASE_PATH", str(db_dir / "qsr.db"))
    from qsr_ics.config import get_export_output_dir

    assert get_export_output_dir() is None
