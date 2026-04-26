"""SQLite schema initialization (project_spec §8)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS employees (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_display_name TEXT NOT NULL,
    employee_hash    TEXT NOT NULL UNIQUE,
    employee_alias   TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS locations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    location_code    TEXT NOT NULL,
    building_nickname TEXT NOT NULL,
    alias            TEXT
);

CREATE TABLE IF NOT EXISTS work_weeks (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id         INTEGER NOT NULL REFERENCES employees(id),
    location_id         INTEGER NOT NULL REFERENCES locations(id),
    week_start          TEXT NOT NULL,
    week_end            TEXT NOT NULL,
    total_hours         REAL NOT NULL,
    generated_timestamp TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(employee_id, week_start, week_end)
);

CREATE TABLE IF NOT EXISTS shifts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    work_week_id INTEGER NOT NULL REFERENCES work_weeks(id),
    shift_date   TEXT NOT NULL,
    day_name     TEXT NOT NULL,
    role_code    TEXT NOT NULL DEFAULT '',
    role_name    TEXT NOT NULL DEFAULT '',
    shift_start  TEXT,
    shift_end    TEXT,
    is_off       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS ingested_sources (
    content_hash TEXT PRIMARY KEY,
    imported_at  TEXT NOT NULL DEFAULT (datetime('now')),
    status       TEXT NOT NULL DEFAULT 'ok'
);
"""


_MIGRATIONS: list[tuple[str, str, str]] = [
    ("locations", "alias", "ALTER TABLE locations ADD COLUMN alias TEXT"),
    ("employees", "employee_alias", "ALTER TABLE employees ADD COLUMN employee_alias TEXT"),
    ("locations", "full_address", "ALTER TABLE locations ADD COLUMN full_address TEXT"),
]


def _run_migrations(conn: sqlite3.Connection) -> None:
    """Apply additive migrations for existing databases (idempotent)."""
    for table_name, col_name, stmt in _MIGRATIONS:
        cur = conn.execute(f"PRAGMA table_info({table_name})")  # noqa: S608
        existing_columns = {row[1] for row in cur.fetchall()}
        if col_name not in existing_columns:
            conn.execute(stmt)

    conn.commit()


def init_db(db_path: str) -> sqlite3.Connection:
    """Create the database file (and parent dirs) and ensure tables exist.

    Returns an open connection with foreign keys enabled.
    """
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA_SQL)
    _run_migrations(conn)
    conn.commit()
    return conn
