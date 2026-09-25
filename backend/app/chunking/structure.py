"""Subtask 1: split the Markdown into sections along its headings and capture
document-level metadata."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ._helpers import iter_lines_outside_fences

_HEADING_RE = re.compile(r"^(#{1,6})\s+(\S.*?)\s*$")
_NUMBER_RE = re.compile(r"^(\d+(?:\.\d+)*|[A-Z](?:\.\d+)*)\s+(\S.*)$")
_VERSION_RE = re.compile(
    r"^\*Release (?P<release>.+?) - (?P<status>.+?) - Document ID (?P<document_id>.+?)\*$"
)
_ENTITIES_RE = re.compile(r"^Entities:\s*(?P<entities>.+)$")


@dataclass
class DocMeta:
    title: str = ""
    release: str = ""
    status: str = ""
    document_id: str = ""
    entities: list[str] = field(default_factory=list)


@dataclass
class MdSection:
    level: int
    number: str
    title: str
    heading_path: list[str]
    body: str


def split_by_structure(markdown: str) -> tuple[DocMeta, list[MdSection]]:
    """Cut `markdown` at its headings.

    Returns the document metadata (title, release line, entities) and one
    `MdSection` per heading, in document order. Empty sections are kept, so
    the heading path stays complete; callers skip them when they emit chunks.
    """
    meta = DocMeta()
    sections: list[MdSection] = []
    stack: list[tuple[int, str]] = []
    current: MdSection | None = None
    body_lines: list[str] = []

    def close() -> None:
        if current is not None:
            current.body = "\n".join(body_lines).strip("\n")
            sections.append(current)

    for line, in_fence in iter_lines_outside_fences(markdown):
        heading = None if in_fence else _HEADING_RE.match(line)
        if heading:
            close()
            level, label = len(heading.group(1)), heading.group(2)
            path = _update_heading_stack(stack, level, label)
            number, title = _split_number(label)
            current = MdSection(level, number, title, path, "")
            body_lines = []
            if level == 1 and not meta.title:
                meta.title = label
            continue
        if current is None:
            continue
        if not in_fence:
            _absorb_metadata(meta, line)
            if _VERSION_RE.match(line.strip()):
                continue
        body_lines.append(line)
    close()
    return meta, sections


def _update_heading_stack(stack: list[tuple[int, str]], level: int, label: str) -> list[str]:
    """Pop siblings/descendants at or below `level`, push the new heading, and
    return the ancestor path (titles, numbers included) ending at this heading."""
    while stack and stack[-1][0] >= level:
        stack.pop()
    stack.append((level, label))
    return [text for _, text in stack]


def _split_number(label: str) -> tuple[str, str]:
    match = _NUMBER_RE.match(label)
    return (match.group(1), match.group(2)) if match else ("", label)


def _absorb_metadata(meta: DocMeta, line: str) -> None:
    stripped = line.strip()
    version = _parse_version_line(stripped)
    if version:
        meta.release = version["release"]
        meta.status = version["status"]
        meta.document_id = version["document_id"]
        return
    entities = _ENTITIES_RE.match(stripped)
    if entities and not meta.entities:
        meta.entities = [e.strip() for e in entities.group("entities").split(",") if e.strip()]


def _parse_version_line(line: str) -> dict[str, str] | None:
    """Inverse of `_version_line` in autosar_pdf/markdown_builder.py."""
    match = _VERSION_RE.match(line)
    return match.groupdict() if match else None
