"""Reusable Rich table styling for work schedule shift types.

Pastel, low-saturation colors for accessibility and readability.
Extensible: add entries to SHIFT_ROW_STYLES or extend get_shift_row_style() for new types.
"""

from __future__ import annotations

# Shift type keys for row styling. OFF = rest; WORK = default for scheduled shifts.
SHIFT_TYPE_OFF = "off"
SHIFT_TYPE_WORK = "work"
# Row was updated this session (overwrite with changes).
SHIFT_TYPE_UPDATED = "updated"

# Pastel text styles (foreground only; no background fills).
# OFF: green-based pastel to convey rest/freedom; WORK: soft blue-neutral.
# UPDATED: distinct text color for changed rows (no background), current session only.
# Low saturation, high brightness to avoid neon and reduce visual strain.
SHIFT_ROW_STYLES: dict[str, str] = {
    SHIFT_TYPE_OFF: "bold rgb(96,152,112)",  # pastel green text
    SHIFT_TYPE_WORK: "rgb(102,128,176)",  # pastel blue-grey text
    SHIFT_TYPE_UPDATED: "bold rgb(180,120,60)",  # amber/gold text for updated rows
}


def get_shift_row_style(is_off: bool, role_code: str = "") -> str:
    """Return the Rich row style for a shift type.

    Args:
        is_off: True for OFF (rest) days.
        role_code: Optional role code; reserved for future per-role styling.

    Returns:
        A Rich style string for use as table.add_row(..., style=...).
        Default is SHIFT_TYPE_WORK pastel when not OFF.
    """
    if is_off:
        return SHIFT_ROW_STYLES[SHIFT_TYPE_OFF]
    # Extensibility: map role_code to a style from SHIFT_ROW_STYLES when needed.
    _ = role_code
    return SHIFT_ROW_STYLES[SHIFT_TYPE_WORK]
