"""Low-level, single-purpose helpers shared by the public autosar_pdf functions.

Nothing here summarizes or rewrites document content: every helper either
locates a position/boundary in the PDF or copies a literal substring out.
"""
from __future__ import annotations

import re

import fitz

COVER_FIELD_LABELS = [
    "Document Title",
    "Document Owner",
    "Document Responsibility",
    "Document Identification No",
    "Document Status",
    "Part of AUTOSAR Standard",
    "Part of Standard Release",
    "Document Change History",
]

_BULLET_FONT_HINT = "CMSY10"
_BULLET_CHARS = ("•", "-", "·")


def extract_cover_fields(page0_text: str) -> dict[str, str]:
    """Parse the AUTOSAR cover-page 'Label \\n Value' metadata table.

    Returns each known label mapped to its literal value text, trimmed.
    """
    fields: dict[str, str] = {}
    for i, label in enumerate(COVER_FIELD_LABELS):
        start = page0_text.find(label)
        if start == -1:
            continue
        value_start = start + len(label)
        end = len(page0_text)
        for other in COVER_FIELD_LABELS[i + 1:]:
            other_pos = page0_text.find(other, value_start)
            if other_pos != -1:
                end = min(end, other_pos)
        fields[label] = page0_text[value_start:end].strip()
    return fields


def find_heading_block(page: fitz.Page, heading_title: str) -> fitz.Rect | None:
    """Return the bounding rect of the whole PDF text block containing
    `heading_title` (covers the case where a "N" number line and the title
    line are merged into a single block), if found."""
    number_prefix = re.match(r"^([\d.]+)\s+(.*)", heading_title)
    search_text = (number_prefix.group(2) if number_prefix else heading_title).strip()
    if not search_text:
        return None
    for block in page.get_text("dict")["blocks"]:
        if block["type"] != 0:
            continue
        block_text = " ".join(
            "".join(s["text"] for s in line["spans"]) for line in block["lines"]
        )
        if search_text in block_text:
            return fitz.Rect(block["bbox"])
    return None


def is_bullet_line(spans: list[dict]) -> bool:
    """True if a text line's first span is a bullet-marker glyph."""
    if not spans:
        return False
    first = spans[0]
    text = first["text"].strip()
    if _BULLET_FONT_HINT in first.get("font", ""):
        return True
    return text in _BULLET_CHARS


_FOOTER_RE = re.compile(r"^\d+\s+of\s+\d+\s*$")
_DOC_ID_RE = re.compile(r"^Document ID\b")
_RELEASE_RE = re.compile(r"^AUTOSAR (CP|AP) R\d{2}-\d{2}\s*$")


def is_furniture_line(text: str, title: str) -> bool:
    """True if `text` is a repeated page header/footer line rather than
    section content: the doc-title line, the release code line, a
    "N of M" page counter, or a "Document ID ..." line."""
    stripped = text.strip()
    if not stripped:
        return False
    if _FOOTER_RE.match(stripped) or _DOC_ID_RE.match(stripped) or _RELEASE_RE.match(stripped):
        return True
    normalized_title = " ".join(title.split())
    return len(stripped) > 3 and stripped in normalized_title


def long_text_blocks(blocks: list[tuple], min_len: int = 50) -> list[tuple]:
    """Filter `page.get_text('blocks')` output down to real paragraph blocks,
    excluding short diagram-label fragments."""
    return [b for b in blocks if len(b[4].strip()) >= min_len]
