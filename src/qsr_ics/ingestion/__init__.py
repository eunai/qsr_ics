"""Ingestion stage: parse .eml input."""

from qsr_ics.ingestion.discovery import discover_eml_files
from qsr_ics.ingestion.eml_parser import parse_eml
from qsr_ics.ingestion.fingerprint import fingerprint_eml_file

__all__ = ["discover_eml_files", "fingerprint_eml_file", "parse_eml"]
