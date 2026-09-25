"""Subtask 5: assemble one Markdown document from Subtasks 1-4's output, in
document order, with no added/summarized/reordered content."""
from __future__ import annotations

import re

import fitz

from .diagrams import DiagramInfo, diagram_to_plantuml, extract_diagrams
from .scope import extract_scope
from .sections import Section, TextBlock, extract_sections
from .tables import TableInfo
from .version import extract_version

_LEADING_BULLET_GLYPH_RE = re.compile(r"^[•·-]\s*")


def build_markdown(doc: fitz.Document, svg_paths: dict[str, str] | None = None) -> str:
    """Build the faithful Markdown rendering of an AUTOSAR PDF.

    `svg_paths` optionally maps a diagram_id to the relative path of its
    already-exported SVG (see diagrams.diagram_to_svg), for embedding.
    """
    svg_paths = svg_paths or {}
    version = extract_version(doc)
    scope = extract_scope(doc)
    sections = extract_sections(doc)
    diagrams_by_page = _group_diagrams_by_page(extract_diagrams(doc))
    rendered_diagram_ids: set[str] = set()

    parts = [f"# {version.title}", _version_line(version), "", "## Scope", scope.text]
    if scope.entities:
        parts.append(f"\nEntities: {', '.join(scope.entities)}")

    for section in sections:
        if _is_scope_section(section):
            continue
        parts.append(_heading_markdown(section))
        parts.append(_blocks_to_markdown(section.blocks))
        for diagram in diagrams_by_page.get(section.page_index, []):
            if diagram.diagram_id in rendered_diagram_ids:
                continue
            rendered_diagram_ids.add(diagram.diagram_id)
            parts.append(_diagram_markdown(doc, diagram, svg_paths.get(diagram.diagram_id)))

    return "\n\n".join(p for p in parts if p)


def _version_line(version) -> str:
    return f"*Release {version.release} - {version.status} - Document ID {version.document_id}*"


def _is_scope_section(section: Section) -> bool:
    return section.title.strip().lower().startswith("scope")


def _heading_markdown(section: Section) -> str:
    hashes = "#" * min(section.level + 1, 6)
    number = f"{section.number} " if section.number else ""
    return f"{hashes} {number}{section.title}"


def _blocks_to_markdown(blocks: list[TextBlock]) -> str:
    lines = []
    for kind, text in blocks:
        if kind == "table":
            lines.append(_table_markdown(text))
        elif kind == "bullet":
            lines.append(f"- {_LEADING_BULLET_GLYPH_RE.sub('', text)}")
        else:
            lines.append(text)
    return "\n\n".join(lines)


def _table_markdown(table: TableInfo) -> str:
    """Caption line + GFM pipe table (header row, separator, body rows)."""
    def row(cells: list[str]) -> str:
        return "| " + " | ".join(cells) + " |"

    lines = [row(table.header), row(["---"] * len(table.header))]
    lines += [row(r + [""] * (len(table.header) - len(r))) for r in table.rows]
    body = "\n".join(lines)
    return f"{table.caption}\n\n{body}" if table.caption else body


def _diagram_markdown(doc: fitz.Document, diagram: DiagramInfo, svg_path: str | None) -> str:
    image_line = (
        f"![Figure {diagram.diagram_id}]({svg_path})"
        if svg_path
        else f"[Figure {diagram.diagram_id} - SVG not exported]"
    )
    plantuml_block = f"```plantuml\n{diagram_to_plantuml(doc, diagram)}```"
    return f"{image_line}\n\n{plantuml_block}"


def _group_diagrams_by_page(diagrams: list[DiagramInfo]) -> dict[int, list[DiagramInfo]]:
    grouped: dict[int, list[DiagramInfo]] = {}
    for diagram in diagrams:
        grouped.setdefault(diagram.page_index, []).append(diagram)
    return grouped
