"""Subtask 4: non-AUTOSAR PDFs to canonical Markdown, locally with PyMuPDF.

Heuristics, in the same spirit as the AUTOSAR parser but without its outline
and cover-page assumptions: headings from font size, tables from
`find_tables`, bullets from leading glyphs, page furniture from repetition.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from ..models import DocFormat, IngestionError, ParsedDocument
from ._table import rows_to_markdown

_BULLET_RE = re.compile(r"^[•·▪◦‣–-]\s+")
_HEADING_SIZE_FACTOR = 1.15  # a block this much larger than body text is a heading
_MAX_HEADING_CHARS = 150
_MAX_HEADING_LINES = 3
_EDGE_BAND = 0.10  # top/bottom share of the page where running headers/footers live
_FURNITURE_PAGE_SHARE = 0.6  # a header/footer repeats on at least this share of pages
_MIN_PAGES_FOR_FURNITURE = 3
_MAX_LEVEL = 6


@dataclass
class _Block:
    kind: str  # "text" | "table"
    y0: float
    text: str  # paragraph text, or the rendered pipe table
    lines: list[str]
    size: float = 0.0
    in_edge_band: bool = False


def parse_pdf(path: Path) -> ParsedDocument:
    path = Path(path)
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise IngestionError(f"{path.name}: cannot read the PDF ({exc})") from exc
    with doc:
        if doc.needs_pass:
            raise IngestionError(f"{path.name}: the PDF is password-protected")
        pages = [_page_blocks(page) for page in doc]
        images = sum(len(page.get_images()) for page in doc)
        metadata_title = (doc.metadata or {}).get("title", "").strip()

    pages = _strip_running_furniture(pages)
    blocks = [block for page in pages for block in page]
    if not any(b.kind == "text" and re.search(r"\w", b.text) for b in blocks) and not any(b.kind == "table" for b in blocks):
        raise IngestionError(f"{path.name}: no text layer found (scanned PDF; OCR is not supported)")

    levels = _heading_levels(blocks)
    title_block = _title_block(blocks, levels)
    if title_block:  # the document title owns `#`; other headings move up a level
        levels = {size: max(level - 1, 2) for size, level in levels.items() if size != title_block.size}
    parts, tables = [], 0
    for block in blocks:
        if block.kind == "table":
            parts.append(block.text)
            tables += 1
        elif block is title_block:
            parts.append(f"# {block.text}")
        else:
            parts.extend(_text_block_to_markdown(block, levels))

    title = (title_block.text if title_block else "") or metadata_title or _first_heading(blocks, levels) or path.stem
    warnings = _warnings(path, pages, images)
    return ParsedDocument("\n\n".join(parts), DocFormat.PDF, title, tables, warnings)


def _page_blocks(page: pymupdf.Page) -> list[_Block]:
    """Text blocks and tables of one page, in reading (top-to-bottom) order."""
    tables = [(t.bbox, t.extract()) for t in page.find_tables().tables if _is_real_table(t)]
    blocks = [
        _Block("table", bbox[1], rows_to_markdown(rows), [])
        for bbox, rows in tables
    ]
    height = page.rect.height
    for raw in page.get_text("dict")["blocks"]:
        if raw["type"] != 0 or _inside_any(raw["bbox"], [bbox for bbox, _ in tables]):
            continue
        lines = [_line_text(line) for line in raw["lines"]]
        lines = [line for line in lines if line]
        if not lines:
            continue
        sizes = [span["size"] for line in raw["lines"] for span in line["spans"] if span["text"].strip()]
        y0, y1 = raw["bbox"][1], raw["bbox"][3]
        blocks.append(_Block("text", y0, " ".join(lines), lines, round(max(sizes) * 2) / 2,
                             y1 < height * _EDGE_BAND or y0 > height * (1 - _EDGE_BAND)))
    return sorted(blocks, key=lambda b: b.y0)


def _is_real_table(table) -> bool:
    """Discard single-cell / single-row grids, which are layout, not tables."""
    return table.row_count >= 2 and table.col_count >= 2


def _inside_any(bbox, regions) -> bool:
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    return any(r[0] <= cx <= r[2] and r[1] <= cy <= r[3] for r in regions)


def _line_text(line: dict) -> str:
    return "".join(span["text"] for span in line["spans"]).strip()


def _strip_running_furniture(pages: list[list[_Block]]) -> list[list[_Block]]:
    """Drop headers, footers and page numbers: edge-band blocks whose text,
    digits masked, repeats on most pages."""
    if len(pages) < _MIN_PAGES_FOR_FURNITURE:
        return pages
    seen = Counter(
        key for page in pages for key in {_furniture_key(b) for b in page if b.kind == "text" and b.in_edge_band}
    )
    threshold = max(_MIN_PAGES_FOR_FURNITURE, math.ceil(len(pages) * _FURNITURE_PAGE_SHARE))
    return [
        [b for b in page if not (b.kind == "text" and b.in_edge_band and seen[_furniture_key(b)] >= threshold)]
        for page in pages
    ]


def _furniture_key(block: _Block) -> str:
    return re.sub(r"\d+", "#", " ".join(block.text.split()))


def _heading_levels(blocks: list[_Block]) -> dict[float, int]:
    """Map each heading font size to a Markdown level (largest = `##`)."""
    sizes = Counter()
    for b in blocks:
        if b.kind == "text":
            sizes[b.size] += len(b.text)
    if not sizes:
        return {}
    body = sizes.most_common(1)[0][0]
    larger = sorted({s for s in sizes if s >= body * _HEADING_SIZE_FACTOR}, reverse=True)
    return {size: min(rank + 2, _MAX_LEVEL) for rank, size in enumerate(larger)}


def _is_heading(block: _Block, levels: dict[float, int]) -> bool:
    return (block.size in levels and len(block.text) <= _MAX_HEADING_CHARS
            and len(block.lines) <= _MAX_HEADING_LINES and bool(re.search(r"\w", block.text)))


def _text_block_to_markdown(block: _Block, levels: dict[float, int]) -> list[str]:
    if not re.search(r"\w", block.text):
        return []  # lone glyphs and rules
    if _is_heading(block, levels):
        return [f"{'#' * levels[block.size]} {block.text}"]
    if any(_BULLET_RE.match(line) for line in block.lines):
        return [f"- {item}" for item in _bullet_items(block.lines)]
    return [block.text]


def _bullet_items(lines: list[str]) -> list[str]:
    """Group lines into items: a bullet glyph starts one, other lines continue it."""
    items: list[str] = []
    for line in lines:
        if _BULLET_RE.match(line) or not items:
            items.append(_BULLET_RE.sub("", line))
        else:
            items[-1] += f" {line}"
    return items


def _title_block(blocks: list[_Block], levels: dict[float, int]) -> _Block | None:
    """The first block, if it is a heading in the largest size used by no other
    block: that is the document title."""
    if not levels:
        return None
    top = min(levels, key=lambda size: levels[size])
    text_blocks = [b for b in blocks if b.kind == "text"]
    candidates = [b for b in text_blocks if b.size == top]
    first = next((b for b in blocks if b.kind == "text" and _is_heading(b, levels)), None)
    return first if first is not None and len(candidates) == 1 and candidates[0] is first else None


def _first_heading(blocks: list[_Block], levels: dict[float, int]) -> str:
    return next((b.text for b in blocks if b.kind == "text" and _is_heading(b, levels)), "")


def _warnings(path: Path, pages: list[list[_Block]], images: int) -> list[str]:
    warnings = []
    empty = [str(i + 1) for i, page in enumerate(pages) if not page]
    if empty and len(empty) < len(pages):
        warnings.append(f"{path.name}: no text on page(s) {', '.join(empty)} (images or scans are not ingested)")
    if images:
        warnings.append(f"{path.name}: {images} image(s) not ingested")
    return warnings
