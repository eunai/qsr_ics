"""Tests for first_run wizard (prompt paths mocked)."""

from __future__ import annotations

from pathlib import Path

import pytest
import typer

from qsr_ics import app_config, first_run
from qsr_ics.app_config import AppUserConfig, load_user_config, save_user_config
from qsr_ics.first_run import _read_yn, run_first_run_wizard_if_needed
from qsr_ics.paths_bootstrap import default_app_root


def test_read_yn_default_when_blank(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(typer, "prompt", lambda *a, **k: "")
    assert _read_yn("OK?", default="y") == "y"


def test_default_app_root_under_documents() -> None:
    assert default_app_root().name == "QSR Schedules"
    assert default_app_root().parent.name == "Documents"


def test_skip_wizard_when_database_set(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "x.db"))
    c = ConsoleShim()
    run_first_run_wizard_if_needed(c)  # type: ignore[arg-type]
    assert not c.written


def test_wizard_completes_with_defaults(
    user_config_isolated: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """User accepts default app root: choose y, all prompts return defaults."""
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    dr = tmp_path / "QSR"
    monkeypatch.setattr(first_run, "default_app_root", lambda: dr)

    prompts: list[str] = []

    def fake_prompt(message: str = "", default: str | None = None, **_kwargs: object) -> str:
        prompts.append(str(message))
        if "default folder" in message.lower() or "Y/n" in message:
            return default or "y"
        if "QSR data folder" in message:
            return ""
        return str(default) if default is not None else ""

    monkeypatch.setattr(typer, "prompt", fake_prompt)
    c = ConsoleShim()
    run_first_run_wizard_if_needed(c)  # type: ignore[arg-type]
    assert dr.joinpath("data").is_dir()
    loaded = load_user_config()
    assert loaded is not None
    assert Path(loaded.app_root).resolve() == dr.resolve()
    assert "Setup complete" in "".join(c.written)


def test_wizard_decline_default_uses_default_when_path_blank(
    user_config_isolated: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Decline default folder but enter no path: falls back to default_app_root()."""
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    dr = tmp_path / "Fallback"
    monkeypatch.setattr(first_run, "default_app_root", lambda: dr)
    n = 0

    def fake_prompt(  # noqa: ANN201
        message: str = "", default: str | None = None, **_kwargs: object
    ) -> str:
        nonlocal n
        n += 1
        s = (message or "").lower()
        if "default" in s and "folder" in s:
            return "n"
        if "path" in s:
            return ""
        return str(default) if default else ""

    monkeypatch.setattr(typer, "prompt", fake_prompt)
    c = ConsoleShim()
    run_first_run_wizard_if_needed(c)  # type: ignore[arg-type]
    assert (dr / "data").is_dir()
    assert (
        "using default" in " ".join(c.written).lower() or "default" in " ".join(c.written).lower()
    )


def test_wizard_custom_data_folder(
    user_config_isolated: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    custom = tmp_path / "MyQSR"

    def fake_prompt(  # noqa: ANN201
        message: str = "", default: str | None = None, **_kwargs: object
    ) -> str:
        s = (message or "").lower()
        if "default" in s and "folder" in s:
            return "n"
        if "path" in s and "qsr" in s:
            return str(custom)
        return str(default) if default else ""

    monkeypatch.setattr(typer, "prompt", fake_prompt)
    c = ConsoleShim()
    run_first_run_wizard_if_needed(c)  # type: ignore[arg-type]
    assert (custom / "data").is_dir()
    loaded = load_user_config()
    assert loaded is not None
    assert Path(loaded.app_root).resolve() == custom.resolve()


def test_wizard_fails_on_os_error(
    user_config_isolated: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    from unittest.mock import patch

    def fake_prompt(  # noqa: ANN201
        message: str = "", default: str | None = None, **_kwargs: object
    ) -> str:
        m = (message or "").lower()
        if "default" in m or "y/n" in m.replace(" ", ""):
            return "y"
        return ""

    monkeypatch.setattr(typer, "prompt", fake_prompt)
    with patch.object(first_run, "ensure_app_root_tree", side_effect=OSError("e")):
        with pytest.raises(typer.Exit) as exc:
            run_first_run_wizard_if_needed(ConsoleShim())  # type: ignore[arg-type]
    assert exc.value.exit_code == 2


def test_skip_when_already_completed(
    user_config_isolated: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    root = tmp_path / "done"
    save_user_config(
        AppUserConfig(app_root=str(root), first_run_completed=True, inbox_path_relative="Inbox")
    )
    run_first_run_wizard_if_needed(ConsoleShim())  # type: ignore[arg-type]
    # Tree ensured
    for sub in ("data", "export", "Inbox"):
        assert (root / sub).is_dir()


class ConsoleShim:
    """Capture Rich console print output."""

    def __init__(self) -> None:
        self.written: list[str] = []

    def print(self, *args: object, **kwargs: object) -> None:  # noqa: ANN401
        self.written.append(" ".join(str(a) for a in args))


@pytest.fixture
def user_config_isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    d = tmp_path / "home_cfg"
    monkeypatch.setattr(app_config, "_USER_CONFIG_DIR", d)
    return d
