"""Subtask 5: adapter over the TASK-201 AUTOSAR PDF parser (reused, not forked)."""
from __future__ import annotations

from pathlib import Path

import pymupdf

from app.parsers.autosar_pdf import (
    build_markdown,
    diagram_to_svg,
    extract_diagrams,
    extract_version,
)

from ..canonical import count_pipe_tables
from ..models import DocFormat, IngestionError, ParsedDocument


def parse_autosar_pdf(path: Path, asset_dir: Path | None = None) -> ParsedDocument:
    """AUTOSAR PDF to Markdown, with text, tables and diagrams (PlantUML + SVG).

    When `asset_dir` is given, each diagram's SVG is written there and the
    Markdown references it by file name; otherwise diagrams keep their
    PlantUML only and the Markdown says the SVG was not exported.
    """
    path = Path(path)
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise IngestionError(f"{path.name}: cannot read the PDF ({exc})") from exc
    try:
        version = extract_version(doc)
        svg_paths = _export_svgs(doc, path, asset_dir) if asset_dir else {}
        markdown = build_markdown(doc, svg_paths)
    finally:
        doc.close()
    return ParsedDocument(markdown, DocFormat.AUTOSAR_PDF, version.title or path.stem, count_pipe_tables(markdown))


def _export_svgs(doc: pymupdf.Document, path: Path, asset_dir: Path) -> dict[str, str]:
    asset_dir.mkdir(parents=True, exist_ok=True)
    svg_paths: dict[str, str] = {}
    for diagram in extract_diagrams(doc):
        name = f"{path.stem}-figure-{diagram.diagram_id}.svg"
        (asset_dir / name).write_text(diagram_to_svg(doc, diagram), encoding="utf-8")
        svg_paths[diagram.diagram_id] = name
    return svg_paths
