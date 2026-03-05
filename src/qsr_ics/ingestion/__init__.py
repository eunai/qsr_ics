"""Ingestion stage: parse .eml input."""

from qsr_ics.ingestion.discovery import discover_eml_files
from qsr_ics.ingestion.eml_parser import parse_eml

__all__ = ["discover_eml_files", "parse_eml"]
