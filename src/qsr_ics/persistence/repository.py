"""Repository layer for schedule persistence with overwrite semantics."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from qsr_ics.models import NormalizedSchedule


class ScheduleRepository:
    """Encapsulates all database operations for the schedule pipeline."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def upsert_employee(self, display_name: str, employee_hash: str) -> int:
        """Insert or update an employee by hash; return the employee id."""
        cur = self._conn.execute(
            "SELECT id FROM employees WHERE employee_hash = ?",
            (employee_hash,),
        )
        row = cur.fetchone()
        if row is not None:
            self._conn.execute(
                "UPDATE employees SET employee_display_name = ?, updated_at = ? WHERE id = ?",
                (display_name, datetime.now().isoformat(), row[0]),
            )
            return int(row[0])

        cur = self._conn.execute(
            "INSERT INTO employees (employee_display_name, employee_hash) VALUES (?, ?)",
            (display_name, employee_hash),
        )
        return int(cur.lastrowid)  # type: ignore[arg-type]

    def upsert_location(self, location_code: str, building_nickname: str) -> int:
        """Insert or return existing location id."""
        cur = self._conn.execute(
            "SELECT id FROM locations WHERE location_code = ? AND building_nickname = ?",
            (location_code, building_nickname),
        )
        row = cur.fetchone()
        if row is not None:
            return int(row[0])

        cur = self._conn.execute(
            "INSERT INTO locations (location_code, building_nickname) VALUES (?, ?)",
            (location_code, building_nickname),
        )
        return int(cur.lastrowid)  # type: ignore[arg-type]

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
