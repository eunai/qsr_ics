"""Tests for SQLite schema initialization."""

import sqlite3
from pathlib import Path

from qsr_ics.persistence.schema import init_db


def test_init_db_creates_tables(in_memory_db: sqlite3.Connection) -> None:
    cur = in_memory_db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = {row[0] for row in cur.fetchall()}
    assert "employees" in tables
    assert "locations" in tables
    assert "work_weeks" in tables
    assert "shifts" in tables
    assert "ingested_sources" in tables


def test_init_db_creates_file(tmp_path: Path) -> None:
    db_path = tmp_path / "sub" / "test.db"
    conn = init_db(str(db_path))
    assert db_path.exists()
    conn.close()


def test_init_db_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    conn1 = init_db(str(db_path))
    conn1.execute(
        "INSERT INTO employees (employee_display_name, employee_hash) VALUES (?, ?)",
        ("Test T", "abc123" * 10 + "abcd"),
    )
    conn1.commit()
    conn1.close()

    conn2 = init_db(str(db_path))
    cur = conn2.execute("SELECT COUNT(*) FROM employees")
    assert cur.fetchone()[0] == 1
    conn2.close()


def test_init_db_foreign_keys_enabled(in_memory_db: sqlite3.Connection) -> None:
    cur = in_memory_db.execute("PRAGMA foreign_keys")
    assert cur.fetchone()[0] == 1


def test_locations_table_has_full_address_column(in_memory_db: sqlite3.Connection) -> None:
    """Migration adds full_address to locations (location enrichment)."""
    cur = in_memory_db.execute("PRAGMA table_info(locations)")
    columns = {row[1] for row in cur.fetchall()}
    assert "full_address" in columns
