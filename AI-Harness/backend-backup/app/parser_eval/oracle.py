"""Subtask 1: read a source file by a route independent of the parsers.

The ingestion parsers use python-docx and PyMuPDF. The oracle reads DOCX from
the raw XML and PDF through pypdf, so a bug shared with the parser cannot hide
loss. It is deliberately simple; what a parser removes on purpose (running
page furniture) is returned separately as the allowed drops.
"""
from __future__ import annotations

import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_WORD_RE = re.compile(r"[^\W_]+")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
_FURNITURE_PAGE_SHARE = 0.6
_MIN_PAGES_FOR_FURNITURE = 3


@dataclass
class Expected:
    """What a faithful ingest of the file must carry."""
    words: Counter = field(default_factory=Counter)
    tables: list[list[list[str]]] = field(default_factory=list)  # table -> row -> cell text
    allowed_drops: list[str] = field(default_factory=list)  # removed on purpose, listed in the report


def words(text: str) -> list[str]:
    """Lower-case alphanumeric words; punctuation and Markdown syntax never count."""
    return [w.lower() for w in _WORD_RE.findall(text)]


def expected_content(path: Path) -> Expected:
    path = Path(path)
    head = path.read_bytes()[:8]
    if head.startswith(b"%PDF-"):
        return _pdf(path)
    if head.startswith(b"PK"):
        return _docx(path)
    return _plain(path)


def _plain(path: Path) -> Expected:
    text = path.read_text(encoding="utf-8", errors="replace")
    tables: list[list[list[str]]] = []
    current: list[list[str]] = []
    for line in text.splitlines() + [""]:
        if _TABLE_ROW_RE.match(line):
            if not _TABLE_SEPARATOR_RE.match(line):
                current.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif current:
            tables.append(current)
            current = []
    return Expected(words=Counter(words(text)), tables=tables)


def _docx(path: Path) -> Expected:
    with zipfile.ZipFile(path) as archive:
        root = etree.fromstring(archive.read("word/document.xml"))
    expected = Expected()
    for table in root.iter(f"{_W}tbl"):
        if any(a.tag == f"{_W}tbl" for a in table.iterancestors()):
            continue  # nested table: its text is counted with the outer cell
        expected.tables.append([[_node_text(cell) for cell in row.findall(f"{_W}tc")]
                                for row in table.findall(f"{_W}tr")])
    expected.words.update(words(_node_text(root.find(f"{_W}body"))))
    return expected


def _node_text(node) -> str:
    """Text of a node: `w:t` runs, one space between paragraphs."""
    paragraphs = [p for p in node.iter(f"{_W}p")]
    return " ".join("".join(t.text or "" for t in p.iter(f"{_W}t")) for p in paragraphs)


def _pdf(path: Path) -> Expected:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = [[ln.strip() for ln in (page.extract_text() or "").splitlines() if ln.strip()]
             for page in reader.pages]
    furniture = _furniture(pages)
    expected = Expected(allowed_drops=sorted(furniture))
    front = _front_matter_pages(reader)
    if front:
        expected.allowed_drops.append(f"pages 1-{front}: front matter before the first outline section")
    for lines in pages[front:]:
        for line in lines:
            if _mask(line) not in furniture:
                expected.words.update(words(line))
    return expected


def _front_matter_pages(reader) -> int:
    """Pages before the first outline (bookmark) entry: cover, disclaimer, contents.

    AUTOSAR documents are ingested section by section from their outline, so
    these pages are dropped on purpose; a PDF without an outline has none.
    """
    first = [reader.get_destination_page_number(item) for item in _flatten(reader.outline)]
    return max(0, min((n for n in first if n is not None and n >= 0), default=0))


def _flatten(outline) -> list:
    flat = []
    for item in outline:
        flat.extend(_flatten(item) if isinstance(item, list) else [item])
    return flat


def _mask(line: str) -> str:
    return re.sub(r"\d+", "#", line)


def _furniture(pages: list[list[str]]) -> set[str]:
    """Lines (digits masked) repeating on most pages: headers, footers, page numbers."""
    if len(pages) < _MIN_PAGES_FOR_FURNITURE:
        return set()
    seen = Counter(m for lines in pages for m in {_mask(ln) for ln in lines})
    return {m for m, n in seen.items() if n >= _FURNITURE_PAGE_SHARE * len(pages)}
