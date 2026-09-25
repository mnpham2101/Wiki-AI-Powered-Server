"""Subtask 5: table extraction, so tables keep their row/column structure
instead of being flattened into paragraph text.

Cell text is copied verbatim (only intra-cell line breaks become spaces).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import fitz

_CAPTION_RE = re.compile(r"^Table\s+(\d+(?:\.\d+)*)\s*:\s*(.+)", re.DOTALL)
_CAPTION_REACH = 30.0  # max gap (pt) between a table and its caption block
_PAGE_BOTTOM = 0.85  # a table ending below this fraction of the page may continue
_PAGE_TOP = 0.2  # ... onto one starting above this fraction of the next page
_MIN_FILLED = 0.3  # a real table has at least this share of non-empty cells


@dataclass(frozen=True)
class TableInfo:
    page_index: int
    page_height: float
    bbox: tuple[float, float, float, float]
    header: list[str]
    rows: list[list[str]]
    caption: str | None = None
    caption_bbox: tuple[float, float, float, float] | None = None


def extract_tables(page: fitz.Page, exclude: list[fitz.Rect] | None = None) -> list[TableInfo]:
    """Find the real tables on a page (not diagram grids in `exclude`), each
    with header row, body rows and its `Table <id>: <caption>` when present."""
    tables = []
    for table in _find_tables(page, exclude or []):
        grid = [[_clean_cell(c) for c in row] for row in table.extract()]
        caption, caption_bbox = _table_caption(page, fitz.Rect(table.bbox))
        tables.append(
            TableInfo(
                page_index=page.number,
                page_height=page.rect.height,
                bbox=tuple(table.bbox),
                header=_table_header(grid),
                rows=grid[1:],
                caption=caption,
                caption_bbox=caption_bbox,
            )
        )
    return tables


def merge_split_tables(tables: list[TableInfo]) -> list[TableInfo]:
    """Join tables continued across a page break (see `join_if_continued`)."""
    merged: list[TableInfo] = []
    for table in tables:
        joined = join_if_continued(merged[-1], table) if merged else None
        if joined:
            merged[-1] = joined
        else:
            merged.append(table)
    return merged


def join_if_continued(prev: TableInfo, table: TableInfo) -> TableInfo | None:
    """`table` continues `prev` when it starts at the top of the next page,
    `prev` ends at the bottom of its page, the column counts match and it has
    no caption of its own. A repeated header row is dropped; otherwise the
    continuation's "header" is really its first data row."""
    if table.page_index != prev.page_index + 1 or table.caption is not None:
        return None
    if len(table.header) != len(prev.header):
        return None
    if prev.bbox[3] < _PAGE_BOTTOM * prev.page_height or table.bbox[1] > _PAGE_TOP * table.page_height:
        return None
    extra = [] if table.header == prev.header else [table.header]
    return TableInfo(
        page_index=prev.page_index,
        page_height=prev.page_height,
        bbox=prev.bbox,
        header=prev.header,
        rows=prev.rows + extra + table.rows,
        caption=prev.caption,
        caption_bbox=prev.caption_bbox,
    )


def _find_tables(page: fitz.Page, exclude: list[fitz.Rect]):
    """`find_tables()` minus false positives: single-row/column grids, mostly
    empty grids, and grids that are really diagram boxes."""
    found = []
    for table in page.find_tables().tables:
        rect = fitz.Rect(table.bbox)
        if table.row_count < 2 or table.col_count < 2:
            continue
        if any(rect.intersects(e) and (rect & e).get_area() > 0.5 * rect.get_area() for e in exclude):
            continue
        cells = [c for row in table.extract() for c in row]
        if sum(1 for c in cells if c and c.strip()) < _MIN_FILLED * len(cells):
            continue
        found.append(table)
    return found


def _table_header(grid: list[list[str]]) -> list[str]:
    return grid[0] if grid else []


def _clean_cell(text: str | None) -> str:
    """Line breaks inside a cell become spaces; `|` is escaped for pipe tables."""
    if not text:
        return ""
    return " ".join(text.split()).replace("|", "\\|")


def _table_caption(page: fitz.Page, table_rect: fitz.Rect) -> tuple[str | None, tuple | None]:
    """`Table <id>: <caption>` from the text block directly above or below."""
    best = None
    for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
        gap = table_rect.y0 - y1 if y1 <= table_rect.y0 else y0 - table_rect.y1
        if gap < -1 or gap > _CAPTION_REACH:
            continue
        if x1 < table_rect.x0 or x0 > table_rect.x1:
            continue
        cleaned = " ".join(text.split())
        if _CAPTION_RE.match(cleaned) and (best is None or gap < best[0]):
            best = (gap, cleaned, (x0, y0, x1, y1))
    return (best[1], best[2]) if best else (None, None)
