"""Helpers for the canonical Markdown contract shared by all parsers.

The contract is what TASK-201 emits and TASK-201-a reads: a `# Title`, a
`*Release <r> - <status> - Document ID <id>*` line, `##…` section headings and
GFM pipe tables. Files that are not AUTOSAR PDFs have no release or document
ID, so the ingestion pipeline supplies them here.
"""
from __future__ import annotations

import hashlib
import re

_VERSION_LINE_RE = re.compile(r"^\*Release .+ - Document ID .+\*$", re.MULTILINE)
_TITLE_RE = re.compile(r"^# (?!#)\s*(\S.*?)\s*$")
_TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


def content_hash(data: bytes) -> str:
    """Synthetic document ID: 12 hex characters of the SHA-256 of the file.

    Hashing the content (not the name) makes re-ingesting an unchanged file
    idempotent and keeps different files from sharing chunk IDs."""
    return hashlib.sha256(data).hexdigest()[:12]


def ensure_header(markdown: str, title: str, document_id: str) -> str:
    """Return `markdown` with the title and release line the chunker expects.

    Already-canonical Markdown (it has a release line) is returned unchanged.
    If the first line is a `# Title`, only the release line is added after it;
    otherwise `# <title>` and the release line are prepended.
    """
    if _VERSION_LINE_RE.search(markdown):
        return markdown
    version = f"*Release n/a - imported - Document ID {document_id}*"
    lines = markdown.split("\n")
    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    if first is not None and _TITLE_RE.match(lines[first]):
        return "\n".join([*lines[: first + 1], "", version, *lines[first + 1:]])
    return f"# {title or 'Untitled'}\n\n{version}\n\n{markdown}"


def first_title(markdown: str) -> str:
    """The text of the first `# Title` line, or an empty string."""
    for line in markdown.split("\n"):
        match = _TITLE_RE.match(line)
        if match:
            return match.group(1)
    return ""


def count_pipe_tables(markdown: str) -> int:
    """Number of GFM pipe tables (a header row followed by a `---` separator)."""
    lines = markdown.split("\n")
    return sum(
        1 for i in range(1, len(lines))
        if _TABLE_SEPARATOR_RE.match(lines[i]) and "|" in lines[i - 1] and "|" in lines[i]
    )
