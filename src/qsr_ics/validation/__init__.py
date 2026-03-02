"""Validation stage: check normalized schedule data before persistence."""

from qsr_ics.validation.validator import ValidationError, validate_schedule

__all__ = ["ValidationError", "validate_schedule"]
