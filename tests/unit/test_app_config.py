"""Unit tests for app_config (paths, user JSON, relocation helpers)."""

from __future__ import annotations

from pathlib import Path

import pytest

from qsr_ics import app_config
from qsr_ics.app_config import (
    AppUserConfig,
    config_file_path,
    get_effective_app_root,
    get_inbox_path_for_app,
    load_user_config,
    maybe_write_readme,
    owned_app_subdirs,
    relocate_app_data,
    save_user_config,
    should_skip_first_run_wizard,
)
from qsr_ics.paths_bootstrap import default_app_root


@pytest.fixture
def user_config_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    cfg_dir = tmp_path / "u"
    monkeypatch.setattr(app_config, "_USER_CONFIG_DIR", cfg_dir)
    return cfg_dir


def test_from_dict_minimal() -> None:
    c = AppUserConfig.from_dict({"app_root": "/tmp/x"})
    assert c.app_root == "/tmp/x"
    assert c.first_run_completed is True
    assert c.inbox_path_relative == "Inbox"


def test_save_and_load_user_config_roundtrip(user_config_home: Path) -> None:
    p = user_config_home / "app.json"
    assert p.parent.is_dir() or not user_config_home.exists()
    save_user_config(
        AppUserConfig(
            app_root="/data/root",
            first_run_completed=True,
            inbox_path_relative="Inbox",
            auto_scan_inbox_on_start=True,
        )
    )
    loaded = load_user_config()
    assert loaded is not None
    assert loaded.app_root == "/data/root"
    assert loaded.auto_scan_inbox_on_start is True


def test_get_effective_app_root_respects_env(
    user_config_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "from_env"
    monkeypatch.setenv("APP_ROOT", str(target))
    assert get_effective_app_root() == target.resolve()


def test_get_effective_app_root_respects_qsr_app_root(
    user_config_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "qsrroot"
    monkeypatch.delenv("APP_ROOT", raising=False)
    monkeypatch.setenv("QSR_APP_ROOT", str(target))
    assert get_effective_app_root() == target.resolve()


def test_config_file_path_matches_user_config_dir(
    user_config_home: Path,
) -> None:
    assert config_file_path() == user_config_home / "app.json"


def test_get_effective_app_root_from_file(
    user_config_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("APP_ROOT", raising=False)
    monkeypatch.delenv("QSR_APP_ROOT", raising=False)
    ar = tmp_path / "saved_root"
    save_user_config(AppUserConfig(app_root=str(ar), first_run_completed=True))
    assert get_effective_app_root() == ar.resolve()


def test_get_effective_falls_back_when_saved_app_root_empty(
    user_config_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Empty ``app_root`` in stored config is treated as unset; use default path."""
    monkeypatch.delenv("APP_ROOT", raising=False)
    monkeypatch.delenv("QSR_APP_ROOT", raising=False)
    save_user_config(
        AppUserConfig(
            app_root="",
            first_run_completed=True,
        )
    )
    assert get_effective_app_root() == default_app_root().resolve()


def test_get_inbox_path_for_app(
    user_config_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "r"
    save_user_config(
        AppUserConfig(app_root=str(root), first_run_completed=True, inbox_path_relative="Dropbox")
    )
    assert get_inbox_path_for_app() == (root / "Dropbox").resolve()


def test_ensure_app_root_tree_creates_subdirs(tmp_path: Path) -> None:
    root = tmp_path / "ap"
    app_config.ensure_app_root_tree(root)
    for name in ("data", "export", "logs", "Inbox", "config"):
        assert (root / name).is_dir()


def test_maybe_write_readme_creates_file(tmp_path: Path) -> None:
    root = tmp_path / "r"
    root.mkdir()
    maybe_write_readme(root)
    readme = root / "README.txt"
    assert readme.is_file()
    assert "Inbox" in readme.read_text(encoding="utf-8")
    maybe_write_readme(root)
    t1 = readme.read_text(encoding="utf-8")
    maybe_write_readme(root)
    assert readme.read_text(encoding="utf-8") == t1


def test_maybe_write_readme_swallows_write_oserror(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import patch

    root = tmp_path / "r2"
    root.mkdir()
    with patch("pathlib.Path.write_text", side_effect=OSError("x")):
        maybe_write_readme(root)
    assert not (root / "README.txt").is_file()


def test_relocate_ignore_noop(tmp_path: Path) -> None:
    old = tmp_path / "o"
    old.mkdir()
    (old / "data").mkdir()
    (old / "data" / "f.txt").write_text("x", encoding="utf-8")
    relocate_app_data(old, tmp_path / "n", "ignore")
    assert (old / "data" / "f.txt").is_file()


def test_relocate_delete_ignores_unlink_oserror(tmp_path: Path) -> None:
    from unittest.mock import patch

    old = tmp_path / "o2"
    old.mkdir()
    f = old / "data"
    f.write_text("x", encoding="utf-8")
    with patch("pathlib.Path.unlink", side_effect=OSError("perm")):
        relocate_app_data(old, tmp_path / "n2", "delete")
    assert f.is_file()


def test_relocate_delete_unlinks_file_leaf(tmp_path: Path) -> None:
    """A mis-owned top-level *file* named like a subdir is still unlinked (best-effort)."""
    old = tmp_path / "o"
    old.mkdir()
    f = old / "data"
    f.write_text("x", encoding="utf-8")
    relocate_app_data(old, tmp_path / "n", "delete")
    assert not f.is_file()


def test_relocate_archive_noop_if_target_name_exists(tmp_path: Path) -> None:
    old = tmp_path / "QSR Schedules"
    old.mkdir()
    from datetime import date

    stamp = date.today().isoformat()
    target = old.parent / f"{old.name} (archived {stamp})"
    target.mkdir()
    relocate_app_data(old, tmp_path / "n", "archive")
    assert old.exists()


def test_relocate_delete_removes_subdirs(tmp_path: Path) -> None:
    old = tmp_path / "o"
    for s in app_config.owned_app_subdirs():
        (old / s).mkdir(parents=True, exist_ok=True)
        (old / s / "x.txt").write_text("1", encoding="utf-8")
    relocate_app_data(old, tmp_path / "n", "delete")
    for s in app_config.owned_app_subdirs():
        assert not (old / s).exists()


def test_relocate_move_subdirs(tmp_path: Path) -> None:
    old, new = tmp_path / "o", tmp_path / "n"
    (old / "data").mkdir(parents=True)
    (old / "data" / "qsr_ics.db").write_bytes(b"db")
    relocate_app_data(old, new, "move")
    assert (new / "data" / "qsr_ics.db").read_bytes() == b"db"
    assert not (old / "data").exists()


def test_relocate_move_raises_if_dest_exists(tmp_path: Path) -> None:
    old, new = tmp_path / "o", tmp_path / "n"
    (old / "data").mkdir(parents=True)
    (new / "data").mkdir(parents=True)
    (old / "data" / "a").write_text("1", encoding="utf-8")
    with pytest.raises(FileExistsError):
        relocate_app_data(old, new, "move")


def test_relocate_archive_renames_root(tmp_path: Path) -> None:
    old = tmp_path / "QSR Schedules"
    old.mkdir()
    (old / "data").mkdir()
    relocate_app_data(old, tmp_path / "new", "archive")
    assert not old.exists()
    archived = [p for p in tmp_path.iterdir() if p.is_dir() and p.name != "new"]
    assert len(archived) == 1
    assert "archived" in archived[0].name
    assert (archived[0] / "data").is_dir()


def test_relocate_unknown_mode(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unknown"):
        relocate_app_data(tmp_path / "a", tmp_path / "b", "nope")


def test_should_skip_first_run_wizard_respects_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(Path("x") / "y.db"))
    assert should_skip_first_run_wizard() is True
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    assert should_skip_first_run_wizard() is False


def test_owned_app_subdirs() -> None:
    assert "Inbox" in owned_app_subdirs()
    assert "data" in owned_app_subdirs()


def test_load_user_config_from_dict_error_returns_none(
    user_config_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_config_home.mkdir(parents=True, exist_ok=True)
    p = user_config_home / "app.json"
    p.write_text('{"app_root": "x", "first_run_completed": true}', encoding="utf-8")

    def _boom(cls: type[AppUserConfig], _d: object) -> AppUserConfig:
        raise TypeError("bad")

    monkeypatch.setattr(AppUserConfig, "from_dict", classmethod(_boom))
    assert load_user_config() is None


def test_load_user_config_dict_missing_app_root_in_dict(user_config_home: Path) -> None:
    user_config_home.mkdir(parents=True, exist_ok=True)
    p = user_config_home / "app.json"
    p.write_text('{"first_run_completed": true}', encoding="utf-8")
    assert load_user_config() is None


def test_load_user_config_dict_without_app_root(user_config_home: Path) -> None:
    user_config_home.mkdir(parents=True, exist_ok=True)
    p = user_config_home / "app.json"
    p.write_text("{}", encoding="utf-8")
    assert load_user_config() is None


def test_load_user_config_invalid_json(user_config_home: Path) -> None:
    p = user_config_home / "app.json"
    user_config_home.mkdir(parents=True, exist_ok=True)
    p.write_text("not json {{{", encoding="utf-8")
    assert load_user_config() is None
