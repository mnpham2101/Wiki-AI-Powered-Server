"""Build small real files (PDF, DOCX) for the ingestion tests."""
from __future__ import annotations

from pathlib import Path

import pymupdf


def make_pdf(path: Path, pages: list[str]) -> Path:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 100), text, fontsize=11)
    doc.save(path)
    doc.close()
    return path
