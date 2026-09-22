"""Subtask 3: diagram ID extraction, plus two faithful representations —
a vector-accurate SVG crop, and a PlantUML placeholder carrying the literal
ID/caption (see PROMPT_task_201.md for why a shape reconstruction is not
attempted: it would require a vision/semantic model, and would stop being
faithful parsing)."""
from __future__ import annotations

import re
from dataclasses import dataclass

import fitz

from ._helpers import long_text_blocks

_CAPTION_RE = re.compile(r"Figure\s+([\d.]+)\s*:\s*(.+)")


@dataclass(frozen=True)
class DiagramInfo:
    diagram_id: str
    caption: str
    page_index: int
    bbox: tuple[float, float, float, float]


def extract_diagrams(doc: fitz.Document) -> list[DiagramInfo]:
    """3a: find every `Figure <id>: <caption>` diagram and its bounding box."""
    diagrams = []
    for page_index in range(len(doc)):
        page = doc[page_index]
        for match in _CAPTION_RE.finditer(page.get_text()):
            diagram_id, caption = match.group(1), match.group(2).strip()
            caption_rect = _caption_rect(page, diagram_id, caption)
            if caption_rect is None:
                continue
            bbox = _diagram_bbox(page, caption_rect)
            diagrams.append(
                DiagramInfo(
                    diagram_id=diagram_id,
                    caption=caption,
                    page_index=page_index,
                    bbox=(bbox.x0, bbox.y0, bbox.x1, bbox.y1),
                )
            )
    return diagrams


def diagram_to_plantuml(diagram: DiagramInfo) -> str:
    """3b: minimal PlantUML placeholder carrying the diagram's literal ID/caption.

    Not a shape reconstruction of the diagram's contents.
    """
    return (
        "@startuml\n"
        f"title Figure {diagram.diagram_id}\n"
        "note as N\n"
        f"{diagram.caption}\n"
        "end note\n"
        "@enduml\n"
    )


def diagram_to_svg(doc: fitz.Document, diagram: DiagramInfo) -> str:
    """3c: vector-faithful SVG crop of the diagram's page region."""
    return _crop_to_svg(doc, diagram.page_index, fitz.Rect(*diagram.bbox))


def _caption_rect(page: fitz.Page, diagram_id: str, caption: str) -> fitz.Rect | None:
    needle = f"Figure {diagram_id}: {caption}"
    rects = page.search_for(needle) or page.search_for(f"Figure {diagram_id}:")
    if not rects:
        return None
    return min(rects, key=lambda r: r.y0)


def _diagram_bbox(page: fitz.Page, caption_rect: fitz.Rect) -> fitz.Rect:
    """Bound the diagram between the last real paragraph above the caption
    and the caption itself, unioned with any vector drawings in that band."""
    blocks = page.get_text("blocks")
    above = [b for b in blocks if b[3] <= caption_rect.y0 - 1]
    paragraphs = long_text_blocks(above)
    top = max((b[3] for b in paragraphs), default=page.rect.y0)

    band_drawings = [d["rect"] for d in page.get_drawings() if top <= d["rect"].y0 and d["rect"].y1 <= caption_rect.y0]
    band_labels = [b for b in above if b[3] > top]

    xs0 = [d.x0 for d in band_drawings] + [b[0] for b in band_labels] + [caption_rect.x0]
    xs1 = [d.x1 for d in band_drawings] + [b[2] for b in band_labels] + [caption_rect.x1]
    left = min(xs0) if xs0 else page.rect.x0
    right = max(xs1) if xs1 else page.rect.x1
    return fitz.Rect(left, top, right, caption_rect.y0)


def _crop_to_svg(doc: fitz.Document, page_index: int, bbox: fitz.Rect) -> str:
    """Copy the clipped page region into a fresh single-page PDF and export
    that as SVG (Page.get_svg_image has no `clip` argument to crop directly)."""
    crop_doc = fitz.open()
    try:
        crop_page = crop_doc.new_page(width=bbox.width, height=bbox.height)
        crop_page.show_pdf_page(crop_page.rect, doc, page_index, clip=bbox)
        return crop_page.get_svg_image()
    finally:
        crop_doc.close()
