"""Tests for config loader (CLI foundation)."""

import os
import typing
from pathlib import Path

import pytest

from qsr_ics import app_config, config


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


def test_get_database_path_reads_environment_each_call(tmp_path: Path) -> None:
    """get_database_path uses os.environ['DATABASE_PATH'] on each call (tests can isolate DB)."""
    from qsr_ics.config import get_database_path

    db1 = tmp_path / "db1" / "a.db"
    db2 = tmp_path / "db2" / "b.db"
    os.environ["DATABASE_PATH"] = str(db1)
    assert get_database_path().resolve() == db1.resolve()
    os.environ["DATABASE_PATH"] = str(db2)
    assert get_database_path().resolve() == db2.resolve()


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
    monkeypatch.setattr(config_module, "_is_system_temp_path", lambda _: False)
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
    monkeypatch.setattr(config_module, "_is_system_temp_path", lambda _: False)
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


def test_is_system_temp_path_returns_true_under_temp(tmp_path: Path) -> None:
    """_is_system_temp_path returns True for a path under the system temp directory."""
    import tempfile

    from qsr_ics.config import _is_system_temp_path

    temp_base = Path(tempfile.gettempdir())
    sub = temp_base / "pytest_export_test"
    assert _is_system_temp_path(sub) is True
    assert _is_system_temp_path(temp_base) is True


def test_get_export_output_dir_returns_none_when_stored_path_is_under_temp(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    """get_export_output_dir returns None and clears state when stored path is under system temp."""
    import tempfile

    import qsr_ics.config as config_module

    db_dir = tmp_path / "data"
    db_dir.mkdir(parents=True)
    state_file = db_dir / "export_output_dir.txt"
    temp_export = Path(tempfile.gettempdir()) / "qsr_export_test"
    state_file.write_text(str(temp_export), encoding="utf-8")
    monkeypatch.setattr(config_module, "DATABASE_PATH", str(db_dir / "qsr.db"))
    from qsr_ics.config import get_export_output_dir

    assert get_export_output_dir() is None
    assert state_file.read_text(encoding="utf-8").strip() == ""


def test_set_export_output_dir_does_not_persist_temp_path(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    """set_export_output_dir does not write state file when path is under system temp."""
    import tempfile

    import qsr_ics.config as config_module

    db_dir = tmp_path / "data"
    db_dir.mkdir(parents=True)
    monkeypatch.setattr(config_module, "DATABASE_PATH", str(db_dir / "qsr.db"))
    from qsr_ics.config import get_export_output_dir, set_export_output_dir

    temp_export = Path(tempfile.gettempdir()) / "qsr_export_do_not_save"
    set_export_output_dir(temp_export)
    assert get_export_output_dir() is None
    state_file = db_dir / "export_output_dir.txt"
    assert not state_file.exists() or state_file.read_text(encoding="utf-8").strip() == ""


def test_default_timezone_returns_utc_when_no_iana_key() -> None:
    """_default_timezone returns UTC when tzinfo has no IANA key (e.g. Windows)."""
    from unittest.mock import MagicMock, patch

    from qsr_ics.config import _default_timezone

    # tzinfo with no .key attribute (or non-string key) triggers fallback
    mock_tz = MagicMock()
    mock_tz.key = None
    with patch("qsr_ics.config.datetime") as mdt:
        mdt.now.return_value.astimezone.return_value.tzinfo = mock_tz
        result = _default_timezone()
    assert result == "UTC"


def test_default_timezone_returns_utc_on_exception() -> None:
    """_default_timezone returns UTC when astimezone raises."""
    from unittest.mock import patch

    from qsr_ics.config import _default_timezone

    with patch("qsr_ics.config.datetime") as mdt:
        mdt.now.return_value.astimezone.side_effect = Exception("tz failure")
        result = _default_timezone()
    assert result == "UTC"


def test_get_database_path_uses_app_root_when_env_unset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from qsr_ics.config import get_database_path

    monkeypatch.delenv("DATABASE_PATH", raising=False)
    ar = tmp_path / "ar"
    monkeypatch.setattr(app_config, "get_effective_app_root", lambda: ar)
    p = get_database_path()
    assert p.resolve() == (ar / "data" / "qsr_ics.db").resolve()
    assert p.parent.is_dir()


def test_get_log_dir_path_uses_app_root_when_env_unset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from qsr_ics.config import get_log_dir_path

    monkeypatch.delenv("LOG_DIR", raising=False)
    ar = tmp_path / "ar2"
    monkeypatch.setattr(app_config, "get_effective_app_root", lambda: ar)
    p = get_log_dir_path()
    assert p == ar / "logs"


def test_get_export_output_dir_read_oserror(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import patch

    from qsr_ics.config import get_export_output_dir

    db_file = tmp_path / "a.db"
    st = tmp_path / "export_output_dir.txt"
    st.write_text(str(tmp_path / "out"), encoding="utf-8")
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    with patch("pathlib.Path.read_text", side_effect=OSError("no read")):
        assert get_export_output_dir() is None


def test_get_export_output_dir_clears_temp_stored_path_even_if_clear_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tempfile
    from unittest.mock import patch

    from qsr_ics.config import get_export_output_dir

    db_dir = tmp_path / "d"
    db_dir.mkdir()
    db_file = db_dir / "a.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    temp_p = Path(tempfile.gettempdir()) / "qsr_cov_nondir"
    state = db_dir / "export_output_dir.txt"
    state.write_text(str(temp_p), encoding="utf-8")
    with patch("pathlib.Path.write_text", side_effect=OSError("cannot clear")):
        assert get_export_output_dir() is None
