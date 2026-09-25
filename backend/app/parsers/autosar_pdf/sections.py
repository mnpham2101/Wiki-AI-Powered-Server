"""Subtask 4: verbatim per-section text extraction, using the PDF's own
outline (TOC) as the section-boundary ground truth. Tables (Subtask 5) are
kept as structured `table` blocks in reading order.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import fitz

from ._helpers import extract_cover_fields, find_heading_block, is_bullet_line, is_furniture_line
from .diagrams import DiagramInfo, extract_diagrams
from .tables import TableInfo, extract_tables, join_if_continued

# ("paragraph" | "bullet", text), ("table", TableInfo) or ("diagram", DiagramInfo)
TextBlock = tuple[str, "str | TableInfo | DiagramInfo"]


@dataclass(frozen=True)
class Section:
    number: str
    title: str
    level: int
    page_index: int
    blocks: list[TextBlock] = field(default_factory=list)


def extract_sections(doc: fitz.Document) -> list[Section]:
    """Extract verbatim text for every outline section, split into
    paragraph/bullet blocks, with running page furniture removed."""
    toc = doc.get_toc()
    if not toc:
        return []
    title = extract_cover_fields(doc[0].get_text()).get("Document Title", "")
    boundaries = _resolve_boundaries(doc, toc)
    diagrams = _diagrams_by_page(doc)
    tables = _tables_by_page(doc, diagrams)
    sections = []
    for (level, toc_title, page_1based), (start, end) in zip(toc, boundaries):
        number, heading_text = _split_number(toc_title)
        blocks = _slice_section_blocks(doc, start, end, title, tables, diagrams)
        sections.append(
            Section(
                number=number,
                title=heading_text,
                level=level,
                page_index=page_1based - 1,
                blocks=blocks,
            )
        )
    return sections


def _diagrams_by_page(doc: fitz.Document) -> dict[int, list[DiagramInfo]]:
    by_page: dict[int, list[DiagramInfo]] = {i: [] for i in range(len(doc))}
    for d in extract_diagrams(doc):
        by_page[d.page_index].append(d)
    return by_page


def _tables_by_page(doc: fitz.Document, diagrams: dict[int, list[DiagramInfo]]) -> dict[int, list[TableInfo]]:
    """Tables per page, skipping grids that are really diagram boxes."""
    return {i: extract_tables(doc[i], [fitz.Rect(*d.bbox) for d in diagrams[i]]) for i in range(len(doc))}


def _split_number(toc_title: str) -> tuple[str, str]:
    parts = toc_title.split(None, 1)
    if parts and all(c.isdigit() or c == "." for c in parts[0]):
        return parts[0], parts[1] if len(parts) > 1 else ""
    return "", toc_title


def _resolve_boundaries(
    doc: fitz.Document, toc: list[tuple[int, str, int]]
) -> list[tuple[tuple[int, float], tuple[int, float]]]:
    """Pair each heading's own-block bottom (its section's start) with the
    next heading's own-block top (its section's end), or end of document for
    the last section."""
    heading_rects: list[tuple[int, fitz.Rect | None]] = []
    for _, title, page_1based in toc:
        page_index = page_1based - 1
        rect = find_heading_block(doc[page_index], title)
        heading_rects.append((page_index, rect))

    last_page = doc[-1]
    doc_end = (len(doc) - 1, last_page.rect.height)

    boundaries = []
    for i, (page_index, rect) in enumerate(heading_rects):
        start = (page_index, rect.y1 if rect else 0.0)
        if i + 1 < len(heading_rects):
            next_page, next_rect = heading_rects[i + 1]
            end = (next_page, next_rect.y0 if next_rect else 0.0)
        else:
            end = doc_end
        boundaries.append((start, end))
    return boundaries


def _slice_section_blocks(
    doc: fitz.Document,
    start: tuple[int, float],
    end: tuple[int, float],
    title: str,
    tables: dict[int, list[TableInfo]],
    diagrams: dict[int, list[DiagramInfo]],
) -> list[TextBlock]:
    start_page, start_y = start
    end_page, end_y = end
    items: list[TextBlock] = []
    for page_index in range(start_page, end_page + 1):
        page = doc[page_index]
        y_lo = start_y if page_index == start_page else 0.0
        y_hi = end_y if page_index == end_page else page.rect.height
        items.extend(_page_blocks_in_range(page, y_lo, y_hi, title, tables[page_index], diagrams[page_index]))
    return _join_continued_tables(items)


def _join_continued_tables(items: list[TextBlock]) -> list[TextBlock]:
    """Merge a table block directly followed by its continuation on the next page."""
    out: list[TextBlock] = []
    for kind, value in items:
        joined = None
        if kind == "table" and out and out[-1][0] == "table":
            joined = join_if_continued(out[-1][1], value)
        if joined:
            out[-1] = ("table", joined)
        else:
            out.append((kind, value))
    return out


def _page_blocks_in_range(
    page: fitz.Page,
    y_lo: float,
    y_hi: float,
    title: str,
    tables: list[TableInfo],
    diagrams: list[DiagramInfo],
) -> list[TextBlock]:
    placed: list[tuple[float, TextBlock]] = []
    in_range = [t for t in tables if t.bbox[1] >= y_lo - 0.5 and t.bbox[3] <= y_hi + 0.5]
    covered = [fitz.Rect(t.bbox) for t in in_range] + [fitz.Rect(t.caption_bbox) for t in in_range if t.caption_bbox]
    placed.extend((t.bbox[1], ("table", t)) for t in in_range)
    # a figure belongs to the section its caption side (bottom edge) falls in
    figures = [d for d in diagrams if y_lo <= d.bbox[3] < y_hi]
    covered += [fitz.Rect(*d.bbox) for d in figures]
    placed.extend((d.bbox[1], ("diagram", d)) for d in figures)
    for block in page.get_text("dict")["blocks"]:
        if block["type"] != 0:
            continue
        bbox = block["bbox"]
        if bbox[1] < y_lo - 0.5 or bbox[3] > y_hi + 0.5:
            continue
        if _within(bbox, covered):
            continue  # table cell/caption or diagram label: emitted with that object
        lines = [l for l in block["lines"] if not _is_furniture(l, title)]
        if not lines:
            continue
        has_bullet = any(is_bullet_line(l["spans"]) for l in lines)
        if has_bullet:
            placed.extend((bbox[1], item) for item in _lines_as_items(lines))
        else:
            text = " ".join("".join(s["text"] for s in l["spans"]) for l in lines).strip()
            if text:
                placed.append((bbox[1], ("paragraph", text)))
    return [item for _, item in sorted(placed, key=lambda p: p[0])]


def _within(bbox: tuple, rects: list[fitz.Rect]) -> bool:
    center = fitz.Point((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
    return any(r.contains(center) for r in rects)


def _is_furniture(line: dict, title: str) -> bool:
    text = "".join(s["text"] for s in line["spans"])
    return is_furniture_line(text, title)


def _lines_as_items(lines: list[dict]) -> list[TextBlock]:
    items: list[TextBlock] = []
    for line in lines:
        text = "".join(s["text"] for s in line["spans"]).strip()
        if not text:
            continue
        kind = "bullet" if is_bullet_line(line["spans"]) else "paragraph"
        items.append((kind, text))
    return items
