"""Tests for config loader (Phase 01)."""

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
