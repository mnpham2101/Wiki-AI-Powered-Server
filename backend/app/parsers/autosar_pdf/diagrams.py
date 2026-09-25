"""Subtask 3: diagram ID extraction, plus two faithful representations — a
vector-accurate SVG crop, and a PlantUML rebuild of the diagram's shapes and
text (nodes, edges, notes, plus the figure ID and caption)."""
from __future__ import annotations

import re
from dataclasses import dataclass

import fitz

from .plantuml_builder import scene_to_plantuml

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


def diagram_to_plantuml(doc: fitz.Document, diagram: DiagramInfo) -> str:
    """3b: PlantUML rebuilt from the diagram's vector shapes and text, with its
    ID and caption (see plantuml_builder.py)."""
    page = doc[diagram.page_index]
    return scene_to_plantuml(page, fitz.Rect(*diagram.bbox), diagram.diagram_id, diagram.caption)


def diagram_to_svg(doc: fitz.Document, diagram: DiagramInfo) -> str:
    """3c: vector-faithful SVG crop of the diagram's page region."""
    return _crop_to_svg(doc, diagram.page_index, fitz.Rect(*diagram.bbox))


def _caption_rect(page: fitz.Page, diagram_id: str, caption: str) -> fitz.Rect | None:
    needle = f"Figure {diagram_id}: {caption}"
    rects = page.search_for(needle) or page.search_for(f"Figure {diagram_id}:")
    if not rects:
        return None
    return min(rects, key=lambda r: r.y0)


_HEADER_FRACTION = 0.09  # running header (logo + title lines) ends above this
_FOOTER_FRACTION = 0.93
_CLUSTER_GAP = 20.0  # max vertical gap (pt) between drawings of one diagram
_CAPTION_GAP = 50.0  # max gap between the caption and the diagram's bottom edge
_BODY_FONT_MIN = 8.5  # prose/table text size; diagram labels are smaller
_PAD = 4.0


def _diagram_bbox(page: fitz.Page, caption_rect: fitz.Rect) -> fitz.Rect:
    """Bound the diagram as the cluster of vector drawings/images that sits
    directly above its caption, plus the text labels touching that cluster."""
    body_top = page.rect.height * _HEADER_FRACTION
    shapes = _shape_rects(page, body_top, caption_rect.y0)
    wide_blocks = _paragraph_rects(page, caption_rect.y0)
    cluster = _cluster_above(shapes, wide_blocks, caption_rect.y0)
    if cluster is None:
        return fitz.Rect(page.rect.x0, caption_rect.y0 - 1, page.rect.x1, caption_rect.y0)
    cluster = _absorb_labels(page, cluster, caption_rect.y0)
    cluster = fitz.Rect(cluster.x0 - _PAD, max(cluster.y0 - _PAD, body_top), cluster.x1 + _PAD, caption_rect.y0 - 1)
    return cluster & page.rect


def _shape_rects(page: fitz.Page, body_top: float, caption_top: float) -> list[fitz.Rect]:
    rects = [d["rect"] for d in page.get_drawings()]
    rects += [fitz.Rect(i["bbox"]) for i in page.get_image_info()]
    rects = [r for r in rects if r.width < page.rect.width * 0.95]  # drop page-wide rules
    return [r for r in rects if r.y0 >= body_top - 1 and r.y1 <= caption_top + 1]


def _paragraph_rects(page: fitz.Page, caption_top: float) -> list[fitz.Rect]:
    """Body-font text blocks above the caption: diagram labels use a smaller
    font than prose, so these end the diagram cluster."""
    rects = []
    for block in page.get_text("dict")["blocks"]:
        if block["type"] != 0 or block["bbox"][3] > caption_top:
            continue
        sizes = [s["size"] for line in block["lines"] for s in line["spans"]]
        if sizes and max(sizes) >= _BODY_FONT_MIN:
            rects.append(fitz.Rect(block["bbox"]))
    return rects


def _cluster_above(shapes: list[fitz.Rect], paragraphs: list[fitz.Rect], caption_top: float) -> fitz.Rect | None:
    """Grow upward from the caption while shapes stay within _CLUSTER_GAP of
    the cluster and no paragraph lies between the shape and the cluster."""
    cluster: fitz.Rect | None = None
    for shape in sorted(shapes, key=lambda r: -r.y1):
        reach = cluster.y0 if cluster else caption_top
        if shape.y1 < reach - (_CLUSTER_GAP if cluster else _CAPTION_GAP):
            break
        if any(shape.y1 <= p.y0 and p.y1 <= reach for p in paragraphs if not _inside(p, cluster)):
            break
        cluster = shape if cluster is None else _union(cluster, shape)
    return cluster


def _union(a: fitz.Rect, b: fitz.Rect) -> fitz.Rect:
    """Rect union that keeps zero-width/height rects (lines), which
    `Rect.__or__` silently ignores."""
    return fitz.Rect(min(a.x0, b.x0), min(a.y0, b.y0), max(a.x1, b.x1), max(a.y1, b.y1))


def _inside(rect: fitz.Rect, outer: fitz.Rect | None) -> bool:
    return outer is not None and outer.contains(rect)


def _absorb_labels(page: fitz.Page, cluster: fitz.Rect, caption_top: float) -> fitz.Rect:
    """Extend the cluster to text spans touching it (edge labels like `1.*`)."""
    probe = fitz.Rect(cluster.x0 - 12, cluster.y0 - 12, cluster.x1 + 12, min(cluster.y1 + 12, caption_top))
    for block in page.get_text("dict", clip=probe)["blocks"]:
        if block["type"] != 0 or block["bbox"][3] > caption_top:
            continue
        sizes = [s["size"] for line in block["lines"] for s in line["spans"]]
        if sizes and max(sizes) < _BODY_FONT_MIN:  # prose above the figure is not a label
            cluster = _union(cluster, fitz.Rect(block["bbox"]))
    return cluster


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
