"""Strips code and image content before it can ever reach condensed session
context (TASK-408) - one shared gate, rather than trusting every call site
that builds a `SessionChunk` to have removed it already.
"""
from __future__ import annotations

import re

_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_HTML_IMG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_RUN_OF_SPACES_RE = re.compile(r"[ \t]+")
_RUN_OF_BLANK_LINES_RE = re.compile(r"\n{3,}")


def contains_code_or_image(text: str) -> bool:
    """True if `text` has a fenced/inline code span or a Markdown/HTML
    image - the check a `SessionChunk` itself runs on construction."""
    return bool(
        _FENCED_CODE_RE.search(text)
        or _INLINE_CODE_RE.search(text)
        or _MD_IMAGE_RE.search(text)
        or _HTML_IMG_RE.search(text)
    )


def strip_images_and_code(text: str) -> str:
    """Remove fenced/inline code and Markdown/HTML images, then collapse
    the whitespace holes they leave behind. Safe to call on plain text with
    no such content - it is returned trimmed and otherwise unchanged."""
    cleaned = _FENCED_CODE_RE.sub(" ", text or "")
    cleaned = _MD_IMAGE_RE.sub(" ", cleaned)
    cleaned = _HTML_IMG_RE.sub(" ", cleaned)
    cleaned = _INLINE_CODE_RE.sub(" ", cleaned)
    cleaned = _RUN_OF_SPACES_RE.sub(" ", cleaned)
    cleaned = _RUN_OF_BLANK_LINES_RE.sub("\n\n", cleaned)
    lines = [line.strip() for line in cleaned.split("\n")]
    return "\n".join(lines).strip()
