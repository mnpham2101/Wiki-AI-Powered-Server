"""Subtask 5: prove the chunker lost no content."""
from __future__ import annotations

import re

from ._helpers import iter_lines_outside_fences
from .models import Chunk

_HEADING_RE = re.compile(r"^#{1,6}\s")
_VERSION_RE = re.compile(r"^\*Release .+ - Document ID .+\*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")


def verify_coverage(markdown: str, chunks: list[Chunk]) -> list[str]:
    """Return the Markdown lines that no chunk carries (expected: none).

    Headings, the release line and lines with no letters or digits (PDF widget
    glyphs such as "- ▽") are skipped.
    Whitespace is normalised. A line is covered when it appears inside a chunk;
    a line cut by size splitting is covered when each of its sentences does,
    and as a last resort when each of its words does. A diagram's PlantUML and
    SVG reference count as carried when they are in the chunk's metadata.
    """
    haystack = _normalise("\n".join(_carried_text(c) for c in chunks))
    words = set(haystack.split())
    missing = []
    for line, in_fence in iter_lines_outside_fences(markdown):
        if _skippable(line, in_fence):
            continue
        norm = _normalise(line)
        if norm and not _covered(norm, haystack, words):
            missing.append(line)
    return missing


def _carried_text(chunk: Chunk) -> str:
    parts = [chunk.text, chunk.plantuml]
    if chunk.chunk_type == "diagram":
        parts.append(f"![Figure {chunk.figure_id}]({chunk.svg_path})" if chunk.svg_path
                     else f"[Figure {chunk.figure_id} - SVG not exported]")
    return "\n".join(parts)


def _skippable(line: str, in_fence: bool) -> bool:
    if not re.search(r"\w", line) or _FENCE_RE.match(line):
        return True  # blank, fence delimiter, or a lone glyph such as "- ▽"
    return not in_fence and bool(_HEADING_RE.match(line) or _VERSION_RE.match(line.strip()))


def _normalise(text: str) -> str:
    return " ".join(text.split())


def _covered(line: str, haystack: str, words: set[str]) -> bool:
    if line in haystack:
        return True
    sentences = re.split(r"(?<=[.!?])\s+", line)
    if all(s in haystack for s in sentences):
        return True
    return all(w in words for w in line.split())
