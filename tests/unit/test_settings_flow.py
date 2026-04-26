"""Tests for flagless Settings (developer skip + a few happy paths; prompts mocked)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from qsr_ics import app_config, settings_flow
from qsr_ics.app_config import AppUserConfig, load_user_config, save_user_config
from qsr_ics.settings_flow import _read_choice, _read_yn, run_settings_menu


class _Console:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def print(self, *args: Any, **kwargs: Any) -> None:
        self.lines.append(" ".join(str(a) for a in args))


@pytest.fixture
def cfg_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    d = tmp_path / "h"
    monkeypatch.setattr(app_config, "_USER_CONFIG_DIR", d)
    return d


def test_settings_prints_yellow_in_developer_mode(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "dev.db"))
    c = _Console()
    run_settings_menu(c)  # type: ignore[arg-type]
    text = " ".join(c.lines)
    assert "DATABASE_PATH" in text
    assert "developer" in text.lower() or "not applied" in text.lower()


def test_read_yn_accepts_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    def p(*_a: object, **_k: object) -> str:
        return "Y"

    monkeypatch.setattr(settings_flow.typer, "prompt", p)
    assert _read_yn("x?") == "y"


def test_read_yn_empty_line_uses_default(monkeypatch: pytest.MonkeyPatch) -> None:
    def p(*_a: object, **_k: object) -> str:
        return ""

    monkeypatch.setattr(settings_flow.typer, "prompt", p)
    assert _read_yn("x?", default="n") == "n"


def test_read_choice_strips_line(monkeypatch: pytest.MonkeyPatch) -> None:
    def p(*_a: object, **_k: object) -> str:
        return "move"

    monkeypatch.setattr(settings_flow.typer, "prompt", p)
    ch = _read_choice("Q", "[a]b [c]d", "c")
    assert ch == "m"


def test_settings_toggle_auto_scan(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Choice 2 toggles auto_scan_inbox_on_start in user config."""
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    root = tmp_path / "app"
    app_config.ensure_app_root_tree(root)
    save_user_config(
        AppUserConfig(app_root=str(root), first_run_completed=True, auto_scan_inbox_on_start=False)
    )

    n = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> object:
        nonlocal n
        n += 1
        if n == 1:
            return "2"
        return "0"

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    c = _Console()
    run_settings_menu(c)  # type: ignore[arg-type]
    reloaded = load_user_config()
    assert reloaded is not None
    assert reloaded.auto_scan_inbox_on_start is True
    assert "saved" in " ".join(c.lines).lower()


def test_settings_change_inbox_subfolder(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    root = tmp_path / "r"
    app_config.ensure_app_root_tree(root)
    save_user_config(AppUserConfig(app_root=str(root), first_run_completed=True))
    choice_n = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> object:
        nonlocal choice_n
        s = str(msg)
        if "Inbox subfolder" in s and "relative" in s:
            return "FromMail"
        if "Choice" in s:
            choice_n += 1
            return "3" if choice_n == 1 else "0"
        return str(default) if default is not None else "0"

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    c = _Console()
    run_settings_menu(c)  # type: ignore[arg-type]
    reloaded = load_user_config()
    assert reloaded is not None
    assert reloaded.inbox_path_relative == "FromMail"
    assert (root / "FromMail").is_dir()


def test_change_app_root_ignore_then_back(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Choice 1: new root, mode ignore, decline install warning; then Back."""
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    old, new = tmp_path / "old_r", tmp_path / "new_r"
    old.mkdir()
    new.mkdir()
    app_config.ensure_app_root_tree(old)
    save_user_config(AppUserConfig(app_root=str(old), first_run_completed=True))
    n_choice = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal n_choice
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            n_choice += 1
            return "1" if n_choice == 1 else "0"
        if "New app root" in m:
            return str(new)
        if "happen" in m or "old" in m.lower() and "data" in m.lower():
            return "ignore"
        if "install" in m.lower() and "project" in m.lower():
            return "n"
        return str(default) if default is not None else ""

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    c = _Console()
    run_settings_menu(c)  # type: ignore[arg-type]
    out = " ".join(c.lines).lower()
    assert "app root" in out or "settings" in out
    wcfg = load_user_config()
    assert wcfg is not None
    assert Path(wcfg.app_root).resolve() == new.resolve()


def test_settings_invalid_menu_choice_then_back(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    root = tmp_path / "m"
    app_config.ensure_app_root_tree(root)
    save_user_config(AppUserConfig(app_root=str(root), first_run_completed=True))
    n = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal n
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            n += 1
            return "99" if n == 1 else "0"
        return str(default) if default is not None else "0"

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    c = _Console()
    run_settings_menu(c)  # type: ignore[arg-type]
    assert "invalid" in " ".join(c.lines).lower()


def test_settings_non_numeric_choice_skips(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    root = tmp_path / "m2"
    app_config.ensure_app_root_tree(root)
    save_user_config(AppUserConfig(app_root=str(root), first_run_completed=True))
    n = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal n
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            n += 1
            if n == 1:
                return "x"
            return "0"
        return str(default) if default is not None else "0"

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    run_settings_menu(_Console())  # type: ignore[arg-type]


def test_change_app_root_blanks_exits(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Empty new path aborts _change_app_root_interactive."""
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    root = tmp_path / "b"
    app_config.ensure_app_root_tree(root)
    save_user_config(AppUserConfig(app_root=str(root), first_run_completed=True))
    n = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal n
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            n += 1
            if n == 1:
                return "1"
            return "0"
        if "New app root" in m:
            return ""
        return str(default) if default is not None else "0"

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    run_settings_menu(_Console())  # type: ignore[arg-type]


def test_change_app_root_mode_cancel(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    old, new = tmp_path / "c_old", tmp_path / "c_new"
    for p in (old, new):
        p.mkdir()
    app_config.ensure_app_root_tree(old)
    save_user_config(AppUserConfig(app_root=str(old), first_run_completed=True))
    state = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal state
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            state += 1
            return "1" if state == 1 else "0"
        if "New app root" in m:
            return str(new)
        if "happen" in m or "qsr" in m.lower() and "data" in m.lower():
            return "c"
        return str(default) if default is not None else "0"

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    w0 = load_user_config()
    run_settings_menu(_Console())  # type: ignore[arg-type]
    w1 = load_user_config()
    assert w0 is not None and w1 is not None
    assert w0.app_root == w1.app_root == str(old)


def test_change_app_root_same_path_shows_message(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    root = tmp_path / "s"
    app_config.ensure_app_root_tree(root)
    save_user_config(AppUserConfig(app_root=str(root), first_run_completed=True))
    n = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal n
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            n += 1
            return "1" if n == 1 else "0"
        if "New app root" in m:
            return str(root)
        return str(default) if default is not None else "0"

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    c = _Console()
    run_settings_menu(c)  # type: ignore[arg-type]
    assert "same" in " ".join(c.lines).lower()


def test_inbox_subfolder_default_when_blank(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Setting Inbox to blank reverts to Inbox."""
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    root = tmp_path / "ib"
    app_config.ensure_app_root_tree(root)
    save_user_config(
        AppUserConfig(app_root=str(root), first_run_completed=True, inbox_path_relative="Custom")
    )
    step = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal step
        s = str(msg)
        if s.strip() == "Choice" or s.startswith("Choice"):
            step += 1
            if step == 1:
                return "3"
            return "0"
        if "Inbox subfolder" in s and "relative" in s:
            return ""
        return str(default) if default is not None else ""

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    run_settings_menu(_Console())  # type: ignore[arg-type]
    fin = load_user_config()
    assert fin is not None
    assert fin.inbox_path_relative == "Inbox"


def test_change_app_root_invalid_relocate_letter(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    old, new = tmp_path / "i_old", tmp_path / "i_new"
    for p in (old, new):
        p.mkdir()
    app_config.ensure_app_root_tree(old)
    save_user_config(AppUserConfig(app_root=str(old), first_run_completed=True))
    step = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal step
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            step += 1
            if step == 1:
                return "1"
            return "0"
        if "New app root" in m:
            return str(new)
        if "happen" in m:
            return "x"
        return str(default) if default is not None else ""

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    c = _Console()
    run_settings_menu(c)  # type: ignore[arg-type]
    assert "invalid" in " ".join(c.lines).lower()


def test_change_app_root_delete_subdirs(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    old, new = tmp_path / "d_old", tmp_path / "d_new"
    old.mkdir()
    new.mkdir()
    app_config.ensure_app_root_tree(old)
    save_user_config(AppUserConfig(app_root=str(old), first_run_completed=True))
    phase = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal phase
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            phase += 1
            if phase == 1:
                return "1"
            return "0"
        if "New app root" in m:
            return str(new)
        if "happen" in m:
            return "d"
        if "deletes" in m.lower() and "proceed" in m.lower():
            return "y"
        if "install" in m.lower() and "project" in m.lower():
            return "n"
        return str(default) if default is not None else ""

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    run_settings_menu(_Console())  # type: ignore[arg-type]
    assert not (old / "data").exists()
    assert load_user_config() is not None


def test_change_app_root_move_migrates_data(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Relocate mode move transfers owned subfolders to the new app root."""
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    old, new = tmp_path / "mv_o", tmp_path / "mv_n"
    old.mkdir()
    new.mkdir()
    app_config.ensure_app_root_tree(old)
    (old / "data" / "marker.txt").write_text("m", encoding="utf-8")
    save_user_config(AppUserConfig(app_root=str(old), first_run_completed=True))
    ph = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal ph
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            ph += 1
            if ph == 1:
                return "1"
            return "0"
        if "New app root" in m:
            return str(new)
        if "happen" in m:
            return "m"
        if "install" in m.lower() and "project" in m.lower():
            return "n"
        return str(default) if default is not None else ""

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    run_settings_menu(_Console())  # type: ignore[arg-type]
    assert (new / "data" / "marker.txt").read_text(encoding="utf-8") == "m"
    final = load_user_config()
    assert final is not None
    assert Path(final.app_root).resolve() == new.resolve()


def test_change_app_root_ensure_tree_oserror(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from unittest.mock import patch

    monkeypatch.delenv("DATABASE_PATH", raising=False)
    old, new = tmp_path / "e_old", tmp_path / "e_new"
    for p in (old, new):
        p.mkdir()
    app_config.ensure_app_root_tree(old)
    save_user_config(AppUserConfig(app_root=str(old), first_run_completed=True))
    ph = 0

    def fake_prompt(  # noqa: ANN201
        msg: str = "", default: object = None, show_default: bool = True, **kw: object
    ) -> str:
        nonlocal ph
        m = str(msg)
        if m.strip() == "Choice" or m.startswith("Choice"):
            ph += 1
            if ph == 1:
                return "1"
            return "0"
        if "New app root" in m:
            return str(new)
        if "happen" in m:
            return "i"
        if "install" in m.lower() and "project" in m.lower():
            return "n"
        return str(default) if default is not None else ""

    monkeypatch.setattr(settings_flow.typer, "prompt", fake_prompt)
    with patch.object(settings_flow, "ensure_app_root_tree", side_effect=OSError("e")):
        c = _Console()
        run_settings_menu(c)  # type: ignore[arg-type]
    assert "could not create" in " ".join(c.lines).lower()
