"""Tests for CLI entrypoint."""

import logging
import os
import subprocess
import sys
import time
import typing
from datetime import UTC
from pathlib import Path

import typer
from typer.testing import CliRunner

from qsr_ics.cli import app
from qsr_ics.persistence import ScheduleRepository, init_db

runner = CliRunner()


def test_sanitize_employee_token_matches_export() -> None:
    from qsr_ics.export import sanitize_employee_token

    assert sanitize_employee_token(" Francisco S. ") == "Francisco_S"
    assert sanitize_employee_token("...") == "employee"


def test_cli_help() -> None:
    """--help exits 0 and shows usage."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "qsr_ics" in result.output
    assert ".eml" in result.output or "eml" in result.output.lower()


def test_python_m_qsr_ics_help() -> None:
    """`python -m qsr_ics --help` exercises package ``__main__``."""
    repo_root = Path(__file__).resolve().parents[2]
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run(
        [sys.executable, "-m", "qsr_ics", "--help"],
        cwd=repo_root,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        env=env,
    )
    assert r.returncode == 0
    out = (r.stdout or "") + (r.stderr or "")
    assert "qsr" in out.lower() or "usage" in out.lower() or "eml" in out.lower()


def test_cli_run_flagless() -> None:
    """Running with no args shows management menu; choosing Quit exits 0."""
    result = runner.invoke(app, [], input="6\n")
    assert result.exit_code == 0
    assert "Management menu" in result.output or "Locations" in result.output


def test_cli_flagless_locations_menu_shows_table() -> None:
    """Flagless: choose Locations then back to menu shows locations table or empty message."""
    result = runner.invoke(app, [], input="1\n6\n")
    assert result.exit_code == 0
    assert "Locations" in result.output
    out = result.output.lower()
    assert "back to menu" in out or "select #" in out or "no locations in database yet" in out


def test_cli_flagless_employees_menu_shows_table() -> None:
    """Flagless: choose Employees then back to menu shows employees table or empty message."""
    result = runner.invoke(app, [], input="2\n6\n")
    assert result.exit_code == 0
    assert "Employees" in result.output
    out = result.output.lower()
    assert "back to menu" in out or "select #" in out or "no employees in database yet" in out


def test_cli_flagless_view_schedule_choice() -> None:
    """Flagless: choose View schedule (3) then Quit (6) hits interactive path."""
    result = runner.invoke(app, [], input="3\n6\n")
    assert result.exit_code == 0
    out = result.output.lower()
    assert "employee" in out or "schedule" in out or "management menu" in out


def test_cli_flagless_locations_change_alias() -> None:
    """Flagless: Locations menu, select #1, change alias, then quit."""
    _ensure_location("555", "Downtown")
    result = runner.invoke(
        app,
        [],
        input="1\n1\n1\nNewLocationAlias\n0\n6\n",
    )
    assert result.exit_code == 0
    assert "Alias updated" in result.output or "updated" in result.output.lower()
    conn = init_db(_cli_db_path())
    repo = ScheduleRepository(conn)
    locations = repo.list_locations()
    conn.close()
    assert any(loc[3] == "NewLocationAlias" for loc in locations)


def test_cli_flagless_employees_change_alias() -> None:
    """Flagless: add schedule, Employees menu, select #1, change alias, then quit."""
    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    runner.invoke(app, ["--eml", str(eml_path)], input="n\nn\nn\n\n")
    conn = init_db(_cli_db_path())
    repo = ScheduleRepository(conn)
    employees = repo.list_employees_with_alias()
    conn.close()
    assert len(employees) >= 1
    result = runner.invoke(
        app,
        [],
        input="2\n1\n1\njane_export\n0\n6\n",
    )
    assert result.exit_code == 0
    assert "Alias updated" in result.output or "updated" in result.output.lower()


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
    # Location (n), alias (n), export (n), output dir (default Enter)
    result = runner.invoke(app, ["--eml", str(eml_path)], input="n\nn\nn\n\n")
    assert result.exit_code == 0
    assert "saved" in result.output.lower() or "Schedule" in result.output


def test_cli_run_with_same_eml_twice_shows_unchanged() -> None:
    """Running --eml twice with same file: first save, second shows unchanged (identical)."""
    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    input_lines = "n\nn\nn\n\n" * 2
    result = runner.invoke(app, ["--eml", str(eml_path), str(eml_path)], input=input_lines)
    assert result.exit_code == 0
    assert "unchanged" in result.output.lower() or "identical" in result.output.lower()


def test_supersede_identical_skips_second_export_prompt() -> None:
    """Identical second file exits before export offer; at most one export prompt."""
    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    input_lines = "n\nn\nn\n\n" * 2
    result = runner.invoke(app, ["--eml", str(eml_path), str(eml_path)], input=input_lines)
    assert result.exit_code == 0
    assert result.output.count("Export this schedule") <= 1


def test_supersede_older_skips_without_replace_prompt(tmp_path: Path) -> None:
    """Older mtime + differing content skips persist without supersede prompt."""
    src = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    first = tmp_path / "first.eml"
    first.write_bytes(src.read_bytes())
    runner.invoke(app, ["--eml", str(first)], input="n\nn\nn\n\n")

    second = tmp_path / "second.eml"
    second.write_text(
        src.read_text(encoding="utf-8").replace("08:00 AM", "09:00 AM", 1), encoding="utf-8"
    )
    os.utime(second, (1_000_000_000, 1_000_000_000))

    result = runner.invoke(app, ["--eml", str(second)], input="")
    assert result.exit_code == 0
    assert "Skipping:" in result.output
    assert "Replace the stored week" not in result.output


def test_supersede_newer_prompts_replace(tmp_path: Path) -> None:
    """Newer mtime + differing content prompts to replace, then continues pipeline."""
    src = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    first = tmp_path / "first.eml"
    first.write_bytes(src.read_bytes())
    runner.invoke(app, ["--eml", str(first)], input="n\nn\nn\n\n")

    second = tmp_path / "second.eml"
    second.write_text(
        src.read_text(encoding="utf-8").replace("08:00 AM", "09:00 AM", 1), encoding="utf-8"
    )
    future = time.time() + 10_000_000
    os.utime(second, (future, future))

    result = runner.invoke(
        app,
        ["--eml", str(second)],
        input="y\nn\nn\nn\n",
    )
    assert result.exit_code == 0
    assert "Replace the stored week" in result.output


def test_parse_work_week_timestamp_sqlite_and_iso() -> None:
    """SQLite TEXT and ISO timestamps parse to UTC-aware datetimes."""

    from qsr_ics.cli import _parse_work_week_timestamp

    a = _parse_work_week_timestamp("2026-01-15 12:30:45")
    assert a.tzinfo == UTC
    b = _parse_work_week_timestamp("2026-01-15T12:30:45")
    assert b.tzinfo == UTC


def test_cli_run_with_multiple_eml_files_sequentially(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    """Running with --eml <first> <second> processes both files in order."""
    first_eml = tmp_path / "first.eml"
    second_eml = tmp_path / "second.eml"
    first_eml.write_text("", encoding="utf-8")
    second_eml.write_text("", encoding="utf-8")
    calls: list[Path] = []

    def _fake_pipeline(path: Path, batch: typing.Any) -> None:
        calls.append(path)

    monkeypatch.setattr("qsr_ics.cli._run_eml_pipeline", _fake_pipeline)

    result = runner.invoke(app, ["--eml", str(first_eml), str(second_eml)])
    assert result.exit_code == 0
    assert calls == [first_eml, second_eml]


def test_cli_run_with_multiple_eml_files_isolates_failures(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    """Running with multiple --eml paths continues even when one fails."""
    first_eml = tmp_path / "first.eml"
    second_eml = tmp_path / "second.eml"
    first_eml.write_text("", encoding="utf-8")
    second_eml.write_text("", encoding="utf-8")
    calls: list[Path] = []

    def _fake_pipeline(path: Path, batch: typing.Any) -> None:
        calls.append(path)
        if path == first_eml:
            raise typer.Exit(1)

    monkeypatch.setattr("qsr_ics.cli._run_eml_pipeline", _fake_pipeline)

    result = runner.invoke(app, ["--eml", str(first_eml), str(second_eml)])
    assert result.exit_code == 1
    assert calls == [first_eml, second_eml]


def test_cli_failure_logging_redacts_eml_path(monkeypatch: typing.Any, tmp_path: Path) -> None:
    """Failed per-file processing logs source_ref, not the raw source path."""
    first_eml = tmp_path / "francis_private_schedule.eml"
    first_eml.write_text("", encoding="utf-8")

    def _fake_pipeline(path: Path, batch: typing.Any) -> None:
        raise typer.Exit(1)

    monkeypatch.setattr("qsr_ics.cli._run_eml_pipeline", _fake_pipeline)

    result = runner.invoke(app, ["--eml", str(first_eml)])
    assert result.exit_code == 1

    logger = logging.getLogger("qsr_ics")
    file_handler = next((h for h in logger.handlers if hasattr(h, "baseFilename")), None)
    assert file_handler is not None
    log_path = Path(file_handler.baseFilename)
    content = log_path.read_text(encoding="utf-8")
    assert "EML_PIPELINE_FAILED" in content
    assert "source_ref" in content
    assert str(first_eml) not in content
    assert first_eml.name not in content


def test_cli_run_with_eml_directory_scans_sorted_files(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    """Directory input discovers .eml files, ignores non-.eml, and sorts."""
    eml_dir = tmp_path / "inbox"
    eml_dir.mkdir(parents=True, exist_ok=True)
    first_eml = eml_dir / "b_schedule.eml"
    second_eml = eml_dir / "A_schedule.eml"
    ignore_txt = eml_dir / "notes.txt"
    first_eml.write_text("", encoding="utf-8")
    second_eml.write_text("", encoding="utf-8")
    ignore_txt.write_text("ignore", encoding="utf-8")

    calls: list[Path] = []

    def _fake_pipeline(path: Path, batch: typing.Any) -> None:
        calls.append(path)

    monkeypatch.setattr("qsr_ics.cli._run_eml_pipeline", _fake_pipeline)

    result = runner.invoke(app, ["--eml", str(eml_dir)])
    assert result.exit_code == 0
    assert calls == [second_eml, first_eml]


def test_cli_run_with_eml_directory_isolates_file_errors(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    """Directory input keeps processing after a per-file pipeline failure."""
    eml_dir = tmp_path / "inbox"
    eml_dir.mkdir(parents=True, exist_ok=True)
    first_eml = eml_dir / "a_schedule.eml"
    second_eml = eml_dir / "b_schedule.eml"
    first_eml.write_text("", encoding="utf-8")
    second_eml.write_text("", encoding="utf-8")

    calls: list[Path] = []

    def _fake_pipeline(path: Path, batch: typing.Any) -> None:
        calls.append(path)
        if path == first_eml:
            raise typer.Exit(1)

    monkeypatch.setattr("qsr_ics.cli._run_eml_pipeline", _fake_pipeline)

    result = runner.invoke(app, ["--eml", str(eml_dir)])
    assert result.exit_code == 1
    assert calls == [first_eml, second_eml]


def test_cli_runs_startup_retention_cleanup(monkeypatch: typing.Any) -> None:
    """CLI startup runs schedule and log retention cleanup."""
    calls = {"schedule": 0, "logs": 0}

    def _schedule(*_args: object, **_kwargs: object) -> int:
        calls["schedule"] += 1
        return 0

    def _logs(*_args: object, **_kwargs: object) -> int:
        calls["logs"] += 1
        return 0

    monkeypatch.setattr("qsr_ics.cli.clean_schedule_retention", _schedule)  # type: ignore[attr-defined]
    monkeypatch.setattr("qsr_ics.cli.clean_log_retention", _logs)  # type: ignore[attr-defined]

    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert calls["schedule"] >= 1
    assert calls["logs"] >= 1


def _cli_db_path() -> str:
    """Return the actual DB path the CLI will use (module-level config)."""
    from qsr_ics.config import get_database_path

    return str(get_database_path())


def _ensure_location(code: str, building: str) -> int:
    """Insert a location into the CLI's actual database; return its id."""
    db_path = _cli_db_path()
    conn = init_db(db_path)
    repo = ScheduleRepository(conn)
    loc_id = repo.upsert_location(code, building)
    conn.commit()
    conn.close()
    return loc_id


def _set_location_alias(location_id: int, alias: str | None) -> None:
    db_path = _cli_db_path()
    conn = init_db(db_path)
    repo = ScheduleRepository(conn)
    repo.set_location_alias(location_id, alias)
    conn.commit()
    conn.close()


def test_cli_alias_list_runs() -> None:
    """alias list exits 0."""
    result = runner.invoke(app, ["alias", "list"])
    assert result.exit_code == 0


def test_cli_alias_list_shows_locations() -> None:
    """alias list displays locations from the database."""
    _ensure_location("333", "Alameda")

    result = runner.invoke(app, ["alias", "list"])
    assert result.exit_code == 0
    assert "333" in result.output
    assert "Alameda" in result.output


def test_cli_alias_set_updates_alias() -> None:
    """alias set interactively sets a location alias."""
    loc_id = _ensure_location("333", "Alameda")

    result = runner.invoke(app, ["alias", "set"], input=f"{loc_id}\nWork @ Little Tokyo\n")
    assert result.exit_code == 0
    assert "alias set" in result.output.lower()

    conn = init_db(_cli_db_path())
    repo = ScheduleRepository(conn)
    locations = repo.list_locations()
    conn.close()
    alias_found = any(loc[3] == "Work @ Little Tokyo" for loc in locations)
    assert alias_found


def test_cli_alias_set_invalid_id() -> None:
    """alias set with invalid location ID shows error."""
    _ensure_location("333", "Alameda")

    result = runner.invoke(app, ["alias", "set"], input="999\n")
    assert result.exit_code == 1
    assert "not found" in result.output.lower()


def test_cli_alias_set_clear() -> None:
    """alias set with empty input clears the alias."""
    loc_id = _ensure_location("333", "Alameda")

    db_path = _cli_db_path()
    conn = init_db(db_path)
    repo = ScheduleRepository(conn)
    repo.set_location_alias(loc_id, "Old Alias")
    conn.commit()
    conn.close()

    result = runner.invoke(app, ["alias", "set"], input=f"{loc_id}\n\n")
    assert result.exit_code == 0
    assert "cleared" in result.output.lower()


def test_cli_eml_wizard_offers_alias_prompt() -> None:
    """--eml wizard asks to set alias when location has none."""
    _ensure_location("100", "TestTown")
    _clear_location_full_address("100", "TestTown")
    db_path = _cli_db_path()
    conn = init_db(db_path)
    repo = ScheduleRepository(conn)
    for loc in repo.list_locations():
        repo.set_location_alias(loc[0], None)
    conn.commit()
    conn.close()

    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    # Location (n), alias (y), My Coffee Shop, export (n), output dir (Enter)
    result = runner.invoke(app, ["--eml", str(eml_path)], input="n\ny\nMy Coffee Shop\nn\n\n")
    assert result.exit_code == 0
    assert "alias" in result.output.lower()
    assert "My Coffee Shop" in result.output


def test_cli_eml_wizard_skips_alias_when_set() -> None:
    """--eml wizard does not ask about alias when one already exists."""
    loc_id = _ensure_location("100", "TestTown")
    _set_location_alias(loc_id, "Work")
    _clear_location_full_address("100", "TestTown")
    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    # Location (n), export (n), output dir (Enter) — alias already set
    result = runner.invoke(app, ["--eml", str(eml_path)], input="n\nn\n\n")
    assert result.exit_code == 0
    assert "set an alias" not in result.output.lower()


def test_cli_eml_wizard_decline_alias() -> None:
    """--eml wizard respects declining alias prompt."""
    db_path = _cli_db_path()
    conn = init_db(db_path)
    repo = ScheduleRepository(conn)
    for loc in repo.list_locations():
        repo.set_location_alias(loc[0], None)
    conn.commit()
    conn.close()

    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    # Location (n), alias (n), export (n), output dir (Enter)
    result = runner.invoke(app, ["--eml", str(eml_path)], input="n\nn\nn\n\n")
    assert result.exit_code == 0
    assert "set an alias for" in result.output.lower()
    assert "alias set:" not in result.output.lower()


def test_cli_keyboard_interrupt_shows_cancelled_message(
    monkeypatch: typing.Any,
) -> None:
    """When KeyboardInterrupt is raised during prompt, show message and exit 130."""
    _ensure_location("100", "TestTown")
    _clear_location_full_address("100", "TestTown")
    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    prompt_count = 0

    def _raise_on_first_prompt(*args: typing.Any, **kwargs: typing.Any) -> str:
        nonlocal prompt_count
        prompt_count += 1
        if prompt_count == 1:
            raise KeyboardInterrupt
        return "n"

    monkeypatch.setattr("typer.prompt", _raise_on_first_prompt)

    result = runner.invoke(app, ["--eml", str(eml_path)])
    assert result.exit_code == 130
    assert "cancelled" in result.output.lower() or "Operation cancelled" in result.output


def test_cli_location_enrichment_saves_full_address(
    monkeypatch: typing.Any,
) -> None:
    """When user answers Y and enters multiline address, it is saved (covers Y branch)."""
    _ensure_location("100", "TestTown")
    _clear_location_full_address("100", "TestTown")

    lines_from_stdin = ["The Coffee Bean", "333 S Alameda St", ""]
    input_iter = iter(lines_from_stdin)

    def _fake_input(prompt: str = "") -> str:
        return next(input_iter, "")

    monkeypatch.setattr("builtins.input", _fake_input)

    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    # y = add address (lines from _fake_input), then n (alias), n (export), output dir
    result = runner.invoke(app, ["--eml", str(eml_path)], input="y\nn\nn\n\n")
    assert result.exit_code == 0
    assert "Full address saved" in result.output


def test_cli_location_enrichment_skipped_when_full_address_stored() -> None:
    """When location already has full_address, no enrichment prompt is shown."""
    db_path = _cli_db_path()
    conn = init_db(db_path)
    repo = ScheduleRepository(conn)
    # Sample schedule uses 100 / TestTown
    repo.upsert_location("100", "TestTown")
    repo.set_location_full_address("100", "TestTown", "123 Main St\nCity, ST 12345")
    conn.commit()
    conn.close()

    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    result = runner.invoke(app, ["--eml", str(eml_path)], input="n\nn\n\n")
    assert result.exit_code == 0
    assert "Would you like to add full address details" not in result.output


def _clear_location_full_address(location_code: str, building_nickname: str) -> None:
    """Clear full_address for a location so the enrichment prompt is shown."""
    db_path = _cli_db_path()
    conn = init_db(db_path)
    repo = ScheduleRepository(conn)
    repo.set_location_full_address(location_code, building_nickname, None)
    conn.close()


def test_cli_eml_export_sets_employee_alias_and_uses_export_dir(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    """When exporting from --eml, default dir is .../export/ (filename has employee prefix)."""
    monkeypatch.setattr("qsr_ics.cli.get_export_output_dir", lambda: None)
    persisted: list[Path] = []
    monkeypatch.setattr("qsr_ics.cli.set_export_output_dir", lambda path: persisted.append(path))
    loc_id = _ensure_location("100", "TestTown")
    _set_location_alias(loc_id, "Work @ Little Tokyo")
    _clear_location_full_address("100", "TestTown")

    captured: dict[str, Path] = {}

    def _fake_export(
        repo: ScheduleRepository, work_week_id: int, timezone_name: str, output_dir: Path
    ) -> Path:
        captured["output_dir"] = output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        fake_output = output_dir / "dummy.ics"
        fake_output.write_text("BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", encoding="utf-8")
        return fake_output

    monkeypatch.setattr("qsr_ics.cli.export_work_week_to_ics", _fake_export)

    schedule_root = tmp_path / "qsr_schedules"
    monkeypatch.setattr("qsr_ics.cli.get_effective_app_root", lambda: schedule_root)
    eml_dir = schedule_root / "francis"
    eml_dir.mkdir(parents=True, exist_ok=True)
    fixture_eml = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    eml_path = eml_dir / fixture_eml.name
    eml_path.write_text(fixture_eml.read_text(encoding="utf-8"), encoding="utf-8")

    # Location (n); alias set so skip; export (y), employee alias (n), output dir (Enter)
    result = runner.invoke(
        app,
        ["--eml", str(eml_path)],
        input="n\ny\nn\n\n",
    )
    assert result.exit_code == 0
    assert "output_dir" in captured
    expected = schedule_root / "export"
    assert captured["output_dir"] == expected
    assert persisted == [expected]


def test_read_yna_prompt_parsing(monkeypatch: typing.Any) -> None:
    """_read_yna_prompt returns y, n, or a; empty/default maps to y."""
    from qsr_ics.cli import _read_yna_prompt

    for raw, expected in [
        ("", "y"),
        ("y", "y"),
        ("Y", "y"),
        ("n", "n"),
        ("N", "n"),
        ("a", "a"),
        ("A", "a"),
    ]:
        monkeypatch.setattr("typer.prompt", lambda *a, _r=raw, **k: _r)
        assert _read_yna_prompt("Test?", default="y") == expected


def test_read_yn_prompt_parsing(monkeypatch: typing.Any) -> None:
    """_read_yn_prompt returns y or n; empty/default maps to y."""
    from qsr_ics.cli import _read_yn_prompt

    for raw, expected in [
        ("", "y"),
        ("y", "y"),
        ("Y", "y"),
        ("n", "n"),
        ("N", "n"),
        ("a", "y"),
    ]:
        monkeypatch.setattr("typer.prompt", lambda *a, _r=raw, **k: _r)
        assert _read_yn_prompt("Test?", default="y") == expected


def test_cli_export_uses_stored_dir_when_valid(monkeypatch: typing.Any, tmp_path: Path) -> None:
    """When saved path is accepted, output dir is not re-entered."""
    stored = tmp_path / "stored_export"
    stored.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("qsr_ics.cli.get_export_output_dir", lambda: stored)
    loc_id = _ensure_location("100", "TestTown")
    _set_location_alias(loc_id, "Work")
    _clear_location_full_address("100", "TestTown")

    prompted: list[str] = []
    input_iter = iter(["n", "y", "n", "y"])

    def _track_prompt(*args: typing.Any, **kwargs: typing.Any) -> str:
        msg = args[0] if args else ""
        prompted.append(msg)
        return next(input_iter, "n")

    monkeypatch.setattr("typer.prompt", _track_prompt)

    def _fake_export(
        repo: ScheduleRepository, work_week_id: int, timezone_name: str, output_dir: Path
    ) -> Path:
        assert output_dir == stored
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir / "dummy.ics"

    monkeypatch.setattr("qsr_ics.cli.export_work_week_to_ics", _fake_export)

    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    result = runner.invoke(app, ["--eml", str(eml_path)])
    assert result.exit_code == 0, result.output
    output_prompts = [p for p in prompted if "Output directory" in p]
    assert len(output_prompts) == 0, "Should not prompt for output dir when stored is set"
    assert any("Export to saved path" in p for p in prompted)


def test_cli_export_declines_saved_dir_and_uses_new_path(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    stored = tmp_path / "stored_export"
    replacement = tmp_path / "replacement_export"
    stored.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("qsr_ics.cli.get_export_output_dir", lambda: stored)
    persisted: list[Path] = []
    monkeypatch.setattr("qsr_ics.cli.set_export_output_dir", lambda path: persisted.append(path))

    loc_id = _ensure_location("100", "TestTown")
    _set_location_alias(loc_id, "Work")
    _clear_location_full_address("100", "TestTown")

    captured: dict[str, Path] = {}

    def _fake_export(
        repo: ScheduleRepository, work_week_id: int, timezone_name: str, output_dir: Path
    ) -> Path:
        captured["output_dir"] = output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir / "dummy.ics"

    monkeypatch.setattr("qsr_ics.cli.export_work_week_to_ics", _fake_export)

    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    result = runner.invoke(
        app,
        ["--eml", str(eml_path)],
        input=f"n\ny\nn\nn\n{replacement}\n",
    )

    assert result.exit_code == 0, result.output
    assert captured["output_dir"] == replacement
    assert persisted == [replacement]


def test_cli_export_declines_saved_dir_then_blank_skips_export(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    stored = tmp_path / "stored_export"
    stored.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("qsr_ics.cli.get_export_output_dir", lambda: stored)

    loc_id = _ensure_location("100", "TestTown")
    _set_location_alias(loc_id, "Work")
    _clear_location_full_address("100", "TestTown")

    exported = False

    def _fake_export(
        repo: ScheduleRepository, work_week_id: int, timezone_name: str, output_dir: Path
    ) -> Path:
        nonlocal exported
        exported = True
        return output_dir / "dummy.ics"

    monkeypatch.setattr("qsr_ics.cli.export_work_week_to_ics", _fake_export)

    eml_path = Path(__file__).parent.parent / "fixtures" / "sample_schedule.eml"
    result = runner.invoke(app, ["--eml", str(eml_path)], input="n\ny\nn\nn\n\n")

    assert result.exit_code == 0, result.output
    assert "Export path is required" in result.output
    assert exported is False


def test_new_export_path_prompt_treats_no_as_cancel(monkeypatch: typing.Any) -> None:
    from qsr_ics.cli import _prompt_for_export_output_dir

    persisted = False
    monkeypatch.setattr("typer.prompt", lambda *args, **kwargs: "no")
    monkeypatch.setattr(
        "qsr_ics.cli.set_export_output_dir",
        lambda path: (_ for _ in ()).throw(AssertionError("should not persist")),
    )

    assert _prompt_for_export_output_dir() is None
    assert persisted is False


def test_cli_employees_alias_set_does_not_affect_other_employee(
    monkeypatch: typing.Any, tmp_path: Path
) -> None:
    """Setting alias for employee #1 does not change employee #2's alias."""
    db_path = tmp_path / "data" / "test.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("qsr_ics.config.DATABASE_PATH", str(db_path))
    monkeypatch.setenv("DATABASE_PATH", str(db_path))

    conn = init_db(str(db_path))
    repo = ScheduleRepository(conn)
    repo.upsert_employee("Jane D", "aa" * 32, None)
    repo.upsert_employee("Francisco S", "bb" * 32, None)
    conn.commit()
    conn.close()

    result = runner.invoke(
        app,
        [],
        input="2\n1\n1\nfirst_alias\n0\n6\n",
    )
    assert result.exit_code == 0

    conn = init_db(str(db_path))
    repo = ScheduleRepository(conn)
    employees = repo.list_employees_with_alias()
    conn.close()
    assert len(employees) == 2, "expected exactly 2 employees"
    assert employees[0][2] == "first_alias", "row #1 should have the new alias"
    assert employees[1][2] is None, "row #2 alias should be unchanged"
