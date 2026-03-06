"""Repository layer for schedule persistence with overwrite semantics."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from qsr_ics.models import NormalizedSchedule


class ScheduleRepository:
    """Encapsulates all database operations for the schedule pipeline."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def upsert_employee(
        self, display_name: str, employee_hash: str, employee_alias: str | None = None
    ) -> int:
        """Insert or update an employee by hash; return the employee id."""
        cur = self._conn.execute(
            "SELECT id, employee_alias FROM employees WHERE employee_hash = ?",
            (employee_hash,),
        )
        row = cur.fetchone()
        if row is not None:
            effective_alias = row[1] if employee_alias is None else employee_alias
            self._conn.execute(
                """UPDATE employees
                   SET employee_display_name = ?, employee_alias = ?, updated_at = ?
                   WHERE id = ?""",
                (display_name, effective_alias, datetime.now().isoformat(), row[0]),
            )
            return int(row[0])

        cur = self._conn.execute(
            """INSERT INTO employees (employee_display_name, employee_hash, employee_alias)
               VALUES (?, ?, ?)""",
            (display_name, employee_hash, employee_alias),
        )
        return int(cur.lastrowid)  # type: ignore[arg-type]

    def upsert_location(
        self, location_code: str, building_nickname: str, alias: str | None = None
    ) -> int:
        """Insert or return existing location id.  Preserves any existing alias."""
        cur = self._conn.execute(
            "SELECT id FROM locations WHERE location_code = ? AND building_nickname = ?",
            (location_code, building_nickname),
        )
        row = cur.fetchone()
        if row is not None:
            return int(row[0])

        cur = self._conn.execute(
            "INSERT INTO locations (location_code, building_nickname, alias) VALUES (?, ?, ?)",
            (location_code, building_nickname, alias),
        )
        return int(cur.lastrowid)  # type: ignore[arg-type]

    def set_location_alias(self, location_id: int, alias: str | None) -> None:
        """Update the alias for a location."""
        self._conn.execute(
            "UPDATE locations SET alias = ? WHERE id = ?",
            (alias, location_id),
        )
        self._conn.commit()

    def set_location_full_address(
        self, location_code: str, building_nickname: str, full_address: str | None
    ) -> None:
        """Set or clear the full address for a location (keyed by code and building nickname)."""
        self._conn.execute(
            "UPDATE locations SET full_address = ? WHERE location_code = ? "
            "AND building_nickname = ?",
            (full_address, location_code, building_nickname),
        )
        self._conn.commit()

    def get_employee_alias_by_hash(self, employee_hash: str) -> str | None:
        """Return employee alias for a hash, or None if unset/not found."""
        cur = self._conn.execute(
            "SELECT employee_alias FROM employees WHERE employee_hash = ?",
            (employee_hash,),
        )
        row = cur.fetchone()
        if row is None:
            return None
        alias = row[0]
        return str(alias) if alias is not None else None

    def set_employee_alias_by_hash(self, employee_hash: str, alias: str | None) -> None:
        """Set employee alias by employee hash."""
        self._conn.execute(
            """UPDATE employees
               SET employee_alias = ?, updated_at = ?
               WHERE employee_hash = ?""",
            (alias, datetime.now().isoformat(), employee_hash),
        )
        self._conn.commit()

    def list_locations(self) -> list[tuple[int, str, str, str | None]]:
        """Return all locations as (id, location_code, building_nickname, alias)."""
        cur = self._conn.execute(
            "SELECT id, location_code, building_nickname, alias FROM locations ORDER BY id"
        )
        return cur.fetchall()

    def save_work_week(self, schedule: NormalizedSchedule) -> int:
        """Persist a full schedule with overwrite-on-conflict semantics.

        Returns the work_week id.
        """
        employee_id = self.upsert_employee(schedule.employee_display_name, schedule.employee_hash)
        location_id = self.upsert_location(schedule.location_code, schedule.building_nickname)

        week_start_iso = schedule.week_start.isoformat()
        week_end_iso = schedule.week_end.isoformat()

        cur = self._conn.execute(
            "SELECT id FROM work_weeks WHERE employee_id = ? AND week_start = ? AND week_end = ?",
            (employee_id, week_start_iso, week_end_iso),
        )
        existing = cur.fetchone()
        if existing is not None:
            old_ww_id = existing[0]
            self._conn.execute("DELETE FROM shifts WHERE work_week_id = ?", (old_ww_id,))
            self._conn.execute("DELETE FROM work_weeks WHERE id = ?", (old_ww_id,))

        cur = self._conn.execute(
            """INSERT INTO work_weeks
               (employee_id, location_id, week_start, week_end, total_hours)
               VALUES (?, ?, ?, ?, ?)""",
            (employee_id, location_id, week_start_iso, week_end_iso, schedule.total_hours),
        )
        ww_id = int(cur.lastrowid)  # type: ignore[arg-type]

        for shift in schedule.shifts:
            self._conn.execute(
                """INSERT INTO shifts
                   (work_week_id, shift_date, day_name, role_code, role_name,
                    shift_start, shift_end, is_off)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    ww_id,
                    shift.shift_date.isoformat(),
                    shift.day_name,
                    shift.role_code,
                    shift.role_name,
                    shift.shift_start.isoformat() if shift.shift_start else None,
                    shift.shift_end.isoformat() if shift.shift_end else None,
                    1 if shift.is_off else 0,
                ),
            )

        self._conn.commit()
        return ww_id

    def list_employees(self) -> list[tuple[int, str, str]]:
        """Return all employees as (id, display_name, hash)."""
        cur = self._conn.execute(
            "SELECT id, employee_display_name, employee_hash FROM employees ORDER BY id"
        )
        return cur.fetchall()

    def list_employees_with_alias(
        self,
    ) -> list[tuple[int, str, str | None]]:
        """Return all employees as (id, display_name, employee_alias) for management UI."""
        cur = self._conn.execute(
            "SELECT id, employee_display_name, employee_alias FROM employees ORDER BY id"
        )
        return cur.fetchall()

    def get_work_weeks_for_employee(self, employee_id: int) -> list[tuple[int, str, str, float]]:
        """Return work weeks for an employee as (id, week_start, week_end, total_hours)."""
        cur = self._conn.execute(
            """SELECT id, week_start, week_end, total_hours
               FROM work_weeks
               WHERE employee_id = ?
               ORDER BY week_start DESC""",
            (employee_id,),
        )
        return cur.fetchall()

    def get_shifts_for_work_week(
        self, work_week_id: int
    ) -> list[tuple[int, str, str, str, str, str | None, str | None, int]]:
        """Return shifts for a work week ordered by date."""
        cur = self._conn.execute(
            """SELECT id, shift_date, day_name, role_code, role_name,
                      shift_start, shift_end, is_off
               FROM shifts
               WHERE work_week_id = ?
               ORDER BY shift_date""",
            (work_week_id,),
        )
        return cur.fetchall()

    def has_any_work_weeks(self) -> bool:
        """Return True when at least one work_week exists."""
        cur = self._conn.execute("SELECT 1 FROM work_weeks LIMIT 1")
        return cur.fetchone() is not None

    def can_offer_export(self) -> bool:
        """Return True only when DB has at least one employee and one schedule."""
        cur = self._conn.execute("SELECT 1 FROM employees LIMIT 1")
        has_employees = cur.fetchone() is not None
        return has_employees and self.has_any_work_weeks()

    def get_export_work_week(
        self, work_week_id: int
    ) -> tuple[str, str, str | None, str, str, str, str, str | None, str | None] | None:
        """Return export metadata for one work week.

        Returns:
            (employee_display_name, employee_hash, employee_alias, location_code,
             building_nickname, week_start, week_end, location_alias, full_address)
        """
        cur = self._conn.execute(
            """SELECT e.employee_display_name, e.employee_hash, e.employee_alias,
                      l.location_code, l.building_nickname,
                      ww.week_start, ww.week_end, l.alias, l.full_address
               FROM work_weeks ww
               JOIN employees e ON e.id = ww.employee_id
               JOIN locations l ON l.id = ww.location_id
               WHERE ww.id = ?""",
            (work_week_id,),
        )
        row = cur.fetchone()
        return row if row is not None else None

    def get_export_shifts_for_work_week(
        self, work_week_id: int
    ) -> list[tuple[str, str, str | None, str | None, int]]:
        """Return shift rows needed for ICS export.

        Returns rows as:
            (shift_date, day_name, shift_start, shift_end, is_off)
        """
        cur = self._conn.execute(
            """SELECT shift_date, day_name, shift_start, shift_end, is_off
               FROM shifts
               WHERE work_week_id = ?
               ORDER BY shift_date""",
            (work_week_id,),
        )
        return cur.fetchall()

    def delete_location(self, location_id: int) -> None:
        """Delete a location and all dependent work_weeks and shifts."""
        cur = self._conn.execute(
            "SELECT id FROM work_weeks WHERE location_id = ?", (location_id,)
        )
        ww_ids = [int(row[0]) for row in cur.fetchall()]
        for ww_id in ww_ids:
            self._conn.execute("DELETE FROM shifts WHERE work_week_id = ?", (ww_id,))
        if ww_ids:
            placeholders = ",".join("?" for _ in ww_ids)
            self._conn.execute(
                f"DELETE FROM work_weeks WHERE id IN ({placeholders})",  # noqa: S608
                tuple(ww_ids),
            )
        self._conn.execute("DELETE FROM locations WHERE id = ?", (location_id,))
        self._conn.commit()

    def delete_employee(self, employee_id: int) -> None:
        """Delete an employee and all dependent work_weeks and shifts."""
        cur = self._conn.execute(
            "SELECT id FROM work_weeks WHERE employee_id = ?", (employee_id,)
        )
        ww_ids = [int(row[0]) for row in cur.fetchall()]
        for ww_id in ww_ids:
            self._conn.execute("DELETE FROM shifts WHERE work_week_id = ?", (ww_id,))
        if ww_ids:
            placeholders = ",".join("?" for _ in ww_ids)
            self._conn.execute(
                f"DELETE FROM work_weeks WHERE id IN ({placeholders})",  # noqa: S608
                tuple(ww_ids),
            )
        self._conn.execute("DELETE FROM employees WHERE id = ?", (employee_id,))
        self._conn.commit()

    def delete_work_weeks_older_than(self, cutoff_week_end: str, today_iso: str) -> int:
        """Delete old work_weeks and related shifts while preserving active current week.

        A week is considered active/current when today is between week_start
        and week_end (inclusive).
        """
        cur = self._conn.execute(
            """SELECT id
               FROM work_weeks
               WHERE week_end < ?
                 AND NOT (week_start <= ? AND week_end >= ?)""",
            (cutoff_week_end, today_iso, today_iso),
        )
        old_ids = [int(row[0]) for row in cur.fetchall()]
        if not old_ids:
            return 0

        placeholders = ",".join("?" for _ in old_ids)
        self._conn.execute(
            f"DELETE FROM shifts WHERE work_week_id IN ({placeholders})",  # noqa: S608
            tuple(old_ids),
        )
        self._conn.execute(
            f"DELETE FROM work_weeks WHERE id IN ({placeholders})",  # noqa: S608
            tuple(old_ids),
        )
        self._conn.commit()
        return len(old_ids)
