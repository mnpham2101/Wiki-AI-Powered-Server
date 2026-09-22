"""Subtask 1: read the version/release identity of an AUTOSAR PDF."""
from __future__ import annotations

from dataclasses import dataclass

import fitz

from ._helpers import extract_cover_fields


@dataclass(frozen=True)
class VersionInfo:
    title: str
    release: str
    document_id: str
    status: str
    standard: str


def extract_version(doc: fitz.Document) -> VersionInfo:
    """Read the release/version and document identity from the cover page.

    Every field is copied verbatim from the cover-page metadata table.
    """
    fields = extract_cover_fields(doc[0].get_text())
    return VersionInfo(
        title=fields.get("Document Title", ""),
        release=fields.get("Part of Standard Release", ""),
        document_id=fields.get("Document Identification No", ""),
        status=fields.get("Document Status", ""),
        standard=fields.get("Part of AUTOSAR Standard", ""),
    )
