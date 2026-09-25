"""Subtask 2: split one section body into an ordered list of typed blocks
(`text`, `table`, `diagram`) so tables and diagrams are never chunked as prose."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_DIAGRAM_IMAGE_RE = re.compile(r"^!\[Figure (?P<id>[^\]]+)\]\((?P<path>[^)]*)\)\s*$")
_DIAGRAM_NOTE_RE = re.compile(r"^\[Figure (?P<id>\S+) - SVG not exported\]\s*$")
_REQUIREMENT_START_RE = re.compile(r"^\[(?P<id>[A-Za-z][\w]*)\].*⌈\s*$")
_REQUIREMENT_END = "⌋"
_TABLE_CAPTION_RE = re.compile(r"^Table\s+(?P<id>[A-Z]?\d+(?:\.\d+)*)\s*:")
_TABLE_SEPARATOR_RE = re.compile(r"^\|(\s*:?-{3,}:?\s*\|)+\s*$")
_CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")
_BULLET_RE = re.compile(r"^- ")


@dataclass
class TextUnit:
    """Smallest piece of prose the size splitter will not cut unless forced."""
    text: str
    requirement_id: str = ""


@dataclass
class Block:
    kind: str  # "text" | "table" | "diagram"
    units: list[TextUnit] = field(default_factory=list)  # text
    caption: str = ""  # table / diagram
    table_id: str = ""
    header: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    raw: str = ""  # table: the verbatim pipe-table lines
    figure_id: str = ""
    svg_path: str = ""
    plantuml: str = ""


def segment_blocks(body: str) -> list[Block]:
    """Split a section body into ordered typed blocks.

    * table   - a GFM pipe table plus the `Table N: ...` caption line above it.
    * diagram - the `![Figure N](svg)` line, its ```plantuml fence and the
                `Figure N: ...` caption paragraph next to it.
    * text    - everything else as units: paragraph, lead-in + bullets, or a
                whole requirement (`[ID] Title ⌈ ... ⌋`, nested tables included).
    """
    lines = body.splitlines()
    blocks: list[Block] = []
    pending: list[TextUnit] = []

    def flush_text() -> None:
        if pending:
            blocks.append(Block("text", units=_group_bullets(pending)))
            pending.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        requirement = _REQUIREMENT_START_RE.match(line)
        if _DIAGRAM_IMAGE_RE.match(line) or _DIAGRAM_NOTE_RE.match(line):
            block, i = _parse_diagram(lines, i, pending)
            flush_text()
            blocks.append(block)
        elif requirement:
            unit, i = _consume_requirement(lines, i, requirement.group("id"))
            pending.append(unit)
        elif _is_table_start(lines, i):
            block, i = _parse_pipe_table(lines, i, pending)
            flush_text()
            blocks.append(block)
        elif _FENCE_RE.match(line):
            unit, i = _consume_fence(lines, i)
            pending.append(unit)
        else:
            unit, i = _consume_paragraph(lines, i)
            pending.append(unit)
    flush_text()
    return blocks


def _consume_paragraph(lines: list[str], i: int) -> tuple[TextUnit, int]:
    start = i
    i += 1
    while i < len(lines) and lines[i].strip() and not _starts_special(lines, i):
        i += 1
    return TextUnit("\n".join(lines[start:i])), i


def _starts_special(lines: list[str], i: int) -> bool:
    """A non-blank line that ends the running paragraph."""
    line = lines[i]
    return bool(
        _DIAGRAM_IMAGE_RE.match(line) or _DIAGRAM_NOTE_RE.match(line)
        or _REQUIREMENT_START_RE.match(line) or _FENCE_RE.match(line) or _is_table_start(lines, i)
    )


def _consume_fence(lines: list[str], i: int) -> tuple[TextUnit, int]:
    start = i
    i += 1
    while i < len(lines) and not _FENCE_RE.match(lines[i]):
        i += 1
    i = min(i + 1, len(lines))
    return TextUnit("\n".join(lines[start:i])), i


def _consume_requirement(lines: list[str], i: int, requirement_id: str) -> tuple[TextUnit, int]:
    start = i
    i += 1
    while i < len(lines) and lines[i].strip() != _REQUIREMENT_END:
        i += 1
    i = min(i + 1, len(lines))
    return TextUnit("\n".join(lines[start:i]).rstrip(), requirement_id), i


def _is_table_start(lines: list[str], i: int) -> bool:
    return (
        lines[i].lstrip().startswith("|")
        and i + 1 < len(lines)
        and bool(_TABLE_SEPARATOR_RE.match(lines[i + 1].strip()))
    )


def _split_cells(line: str) -> list[str]:
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") and not inner.endswith("\\|") else inner
    return [cell.strip() for cell in _CELL_SPLIT_RE.split(inner)]


def _parse_pipe_table(lines: list[str], i: int, pending: list[TextUnit]) -> tuple[Block, int]:
    start = i
    while i < len(lines) and lines[i].lstrip().startswith("|"):
        i += 1
    table_lines = lines[start:i]
    header = _split_cells(table_lines[0])
    rows = [_split_cells(row) for row in table_lines[2:]]
    caption, table_id = _take_table_caption(pending)
    return Block("table", caption=caption, table_id=table_id, header=header, rows=rows,
                 raw="\n".join(table_lines)), i


def _take_table_caption(pending: list[TextUnit]) -> tuple[str, str]:
    """Pop a `Table N: ...` one-line paragraph sitting directly above a table."""
    if pending and "\n" not in pending[-1].text:
        match = _TABLE_CAPTION_RE.match(pending[-1].text)
        if match:
            return pending.pop().text, match.group("id")
    return "", ""


def _parse_diagram(lines: list[str], i: int, pending: list[TextUnit]) -> tuple[Block, int]:
    match = _DIAGRAM_IMAGE_RE.match(lines[i])
    if match:
        figure_id, svg_path = match.group("id"), match.group("path")
    else:
        figure_id, svg_path = _DIAGRAM_NOTE_RE.match(lines[i]).group("id"), ""
    i += 1
    plantuml = ""
    j = _skip_blank(lines, i)
    if j < len(lines) and _FENCE_RE.match(lines[j]):
        fence_end = j + 1
        while fence_end < len(lines) and not _FENCE_RE.match(lines[fence_end]):
            fence_end += 1
        plantuml = "\n".join(lines[j + 1:fence_end]) + "\n"
        i = min(fence_end + 1, len(lines))
    caption = _take_figure_caption_before(pending, figure_id)
    if not caption:
        caption, i = _take_figure_caption_after(lines, i, figure_id)
    return Block("diagram", caption=caption, figure_id=figure_id, svg_path=svg_path, plantuml=plantuml), i


def _skip_blank(lines: list[str], i: int) -> int:
    while i < len(lines) and not lines[i].strip():
        i += 1
    return i


def _figure_caption_re(figure_id: str) -> re.Pattern[str]:
    return re.compile(rf"^Figure\s+{re.escape(figure_id)}\s*:")


def _take_figure_caption_before(pending: list[TextUnit], figure_id: str) -> str:
    if pending and _figure_caption_re(figure_id).match(pending[-1].text):
        return pending.pop().text
    return ""


def _take_figure_caption_after(lines: list[str], i: int, figure_id: str) -> tuple[str, int]:
    j = _skip_blank(lines, i)
    if j < len(lines) and _figure_caption_re(figure_id).match(lines[j]):
        unit, end = _consume_paragraph(lines, j)
        return unit.text, end
    return "", i


def _group_bullets(units: list[TextUnit]) -> list[TextUnit]:
    """Keep a lead-in line ending in ':' together with the bullets after it,
    and consecutive bullets together, so a list is never separated from its intro."""
    grouped: list[TextUnit] = []
    for unit in units:
        previous = grouped[-1] if grouped else None
        last_part = previous.text.rstrip().split("\n\n")[-1] if previous else ""
        joins_previous = (
            previous is not None
            and _BULLET_RE.match(unit.text)
            and not unit.requirement_id
            and not previous.requirement_id
            and (_BULLET_RE.match(last_part) or last_part.endswith(":"))
        )
        if joins_previous:
            previous.text = f"{previous.text}\n\n{unit.text}"
        else:
            grouped.append(TextUnit(unit.text, unit.requirement_id))
    return grouped
