"""Parse QSR schedule .eml files using stdlib email into RawSchedule."""

from __future__ import annotations

import email
import email.message
import email.policy
import re
from html import unescape
from pathlib import Path

from qsr_ics.models import RawSchedule, RawShift

_DAY_NAMES = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}

_DAY_PATTERN = re.compile(
    r"^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(\d{2}/\d{2})$"
)
_TIME_PATTERN = re.compile(r"^\d{1,2}:\d{2}\s*[AP]M\s*-\s*\d{1,2}:\d{2}\s*[AP]M$")
_HEADER_PATTERN = re.compile(
    r"^(\d+)\s+(.+?)\s*-\s*.+?Schedule for [Ww]ork [Ww]eek\s+"
    r"(\d{2}/\d{2}/\d{2})\s+to\s+(\d{2}/\d{2}/\d{2})\s*:?$"
)
_TOTAL_HOURS_PATTERN = re.compile(r"^Total Hours:\s*([\d.]+)$")

# Line that looks like a forwarding artifact (not an employee name)
_FORWARD_ARTIFACT = re.compile(r"^(----------|Forwarded|From:|Date:|Subject:|To:)", re.IGNORECASE)


def _strip_html(html: str) -> list[str]:
    """Convert HTML body to lines of text by splitting on <br> tags."""
    text = html.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&nbsp;", " ").replace("\xa0", " ")
    text = unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    return [line for line in lines if line]


def parse_eml(path: Path) -> RawSchedule:
    """Parse a QSR schedule .eml file and return a RawSchedule.

    Raises FileNotFoundError if path does not exist.
    Raises ValueError if the email cannot be parsed into a schedule.
    """
    raw_bytes = path.read_bytes()
    msg: email.message.EmailMessage = email.message_from_bytes(
        raw_bytes, policy=email.policy.default
    )

    body = _extract_body(msg)
    lines = _strip_html(body)

    return _parse_lines(lines)


def _extract_body(msg: email.message.EmailMessage) -> str:
    """Extract the HTML (or plain-text) body content from the message."""
    body_part = msg.get_body(preferencelist=("html", "plain"))
    if body_part is None:
        raise ValueError("EML has no text/html or text/plain body part.")
    content: str = body_part.get_content()
    return content


def _find_employee_name_before_header(lines: list[str], header_idx: int) -> str:
    """Return employee name from last non-empty line before header_idx that looks like a name."""
    for i in range(header_idx - 1, -1, -1):
        line = lines[i].strip()
        if not line:
            continue
        if _FORWARD_ARTIFACT.match(line):
            continue
        if len(line) > 120:
            continue
        return line.rstrip(",").strip()
    raise ValueError("Could not extract employee name before schedule header.")


def _parse_lines(lines: list[str]) -> RawSchedule:
    """Extract schedule fields from the text lines of the email body.

    Supports both original QSR emails (first line = name) and forwarded emails
    (schedule block appears after "Forwarded message" etc.). Locates the schedule
    by the location/work-week header, then takes the employee name from the line
    immediately before that header.
    """
    if not lines:
        raise ValueError("Empty email body.")

    header_idx: int | None = None
    for i, line in enumerate(lines):
        if _HEADER_PATTERN.match(line):
            header_idx = i
            break
    if header_idx is None:
        raise ValueError("Could not extract week start/end dates from email body.")

    header_match = _HEADER_PATTERN.match(lines[header_idx])
    assert header_match is not None
    location_header = lines[header_idx]
    week_start_str = header_match.group(3)
    week_end_str = header_match.group(4)

    employee_full_name = _find_employee_name_before_header(lines, header_idx)
    if not employee_full_name:
        raise ValueError("Could not extract employee name from email body.")

    total_hours_str = "0"
    day_start_idx = header_idx + 1
    while day_start_idx < len(lines):
        if _DAY_PATTERN.match(lines[day_start_idx]):
            break
        hours_match = _TOTAL_HOURS_PATTERN.match(lines[day_start_idx])
        if hours_match:
            total_hours_str = hours_match.group(1)
        day_start_idx += 1

    shifts = _parse_day_blocks(lines[day_start_idx:])

    return RawSchedule(
        employee_full_name=employee_full_name,
        location_header=location_header,
        week_start_str=week_start_str,
        week_end_str=week_end_str,
        total_hours_str=total_hours_str,
        shifts=shifts,
    )


def _parse_day_blocks(lines: list[str]) -> list[RawShift]:
    """Parse day blocks from the remaining lines."""
    shifts: list[RawShift] = []
    i = 0
    while i < len(lines):
        day_match = _DAY_PATTERN.match(lines[i])
        if not day_match:
            i += 1
            continue

        day_name = day_match.group(1)
        date_str = day_match.group(2)
        i += 1

        if i < len(lines) and lines[i].upper() == "OFF":
            shifts.append(
                RawShift(
                    day_name=day_name,
                    date_str=date_str,
                    role_line=None,
                    time_line=None,
                    is_off=True,
                )
            )
            i += 1
            continue

        role_line = None
        time_line = None
        if i < len(lines) and not _DAY_PATTERN.match(lines[i]):
            role_line = lines[i]
            i += 1
        if i < len(lines) and _TIME_PATTERN.match(lines[i]):
            time_line = lines[i]
            i += 1

        shifts.append(
            RawShift(
                day_name=day_name,
                date_str=date_str,
                role_line=role_line,
                time_line=time_line,
                is_off=False,
            )
        )

    return shifts
