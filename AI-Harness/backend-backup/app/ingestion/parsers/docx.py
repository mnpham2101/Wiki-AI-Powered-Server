"""Subtask 3: Word (.docx) to canonical Markdown, tables kept where the author put them."""
from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

from ..models import DocFormat, IngestionError, ParsedDocument
from ._table import rows_to_markdown

_HEADING_STYLE_RE = re.compile(r"^Heading\s+(\d)$", re.IGNORECASE)
_MAX_LEVEL = 6


def parse_docx(path: Path) -> ParsedDocument:
    """Walk the document body in order and emit Markdown.

    `Title` becomes `# Title`; `Heading N` becomes `#` x (N+1), one level
    deeper, because the title owns the single `#` (as in AUTOSAR Markdown).
    List paragraphs become `- ` bullets, tables become pipe tables. Headers,
    footers and images are not ingested; images are reported in `warnings`.
    A nested table is flattened into the text of the cell that holds it.
    """
    path = Path(path)
    try:
        document = docx.Document(str(path))
    except Exception as exc:  # python-docx raises several types for damaged files
        raise IngestionError(f"{path.name}: cannot read the Word document ({exc})") from exc

    parts: list[str] = []
    title = ""
    tables = 0
    for block in _iter_body(document):
        if isinstance(block, Table):
            markdown = _table_to_markdown(block)
            if markdown:
                parts.append(markdown)
                tables += 1
            continue
        line = _paragraph_to_markdown(block)
        if not line:
            continue
        if line.startswith("# ") and not title:
            title = line[2:]
        parts.append(line)

    markdown = "\n\n".join(parts)
    if not markdown.strip():
        raise IngestionError(f"{path.name}: the Word document has no text")
    warnings = _warnings(path, document)
    return ParsedDocument(markdown, DocFormat.DOCX, title or path.stem, tables, warnings)


def _iter_body(document) -> Iterator[Paragraph | Table]:
    """Paragraphs and tables in document order (python-docx lists them apart)."""
    for child in document.element.body.iterchildren():
        if child.tag.endswith("}p"):
            yield Paragraph(child, document)
        elif child.tag.endswith("}tbl"):
            yield Table(child, document)


def _paragraph_to_markdown(paragraph: Paragraph) -> str:
    text = " ".join(paragraph.text.split())
    if not text:
        return ""
    style = paragraph.style.name if paragraph.style is not None else ""
    if style.lower() == "title":
        return f"# {text}"
    level = _heading_level(style)
    if level:
        return f"{'#' * min(level + 1, _MAX_LEVEL)} {text}"
    if _is_list_item(paragraph, style):
        return f"- {text}"
    return text


def _heading_level(style_name: str) -> int:
    match = _HEADING_STYLE_RE.match(style_name)
    return int(match.group(1)) if match else 0


def _is_list_item(paragraph: Paragraph, style_name: str) -> bool:
    if style_name.lower().startswith("list"):
        return True
    properties = paragraph._p.pPr
    return properties is not None and properties.numPr is not None


def _table_to_markdown(table: Table) -> str:
    """Rows of cell text. python-docx repeats a merged cell's text in every
    grid slot it spans, so each row keeps its full context."""
    return rows_to_markdown([[_cell_text(cell) for cell in row.cells] for row in table.rows])


def _cell_text(cell) -> str:
    """The cell's paragraphs, then any nested table flattened row by row, so
    its words stay in the cell instead of being dropped."""
    parts = [cell.text]
    for nested in cell.tables:
        parts.extend(" ".join(_cell_text(c) for c in row.cells) for row in nested.rows)
    return "; ".join(part for part in parts if part.strip())


def _warnings(path: Path, document) -> list[str]:
    warnings = []
    if document.inline_shapes:
        warnings.append(f"{path.name}: {len(document.inline_shapes)} image(s) not ingested")
    return warnings
