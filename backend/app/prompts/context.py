"""Numbered context block for the user message (TASK-304).

Layout per item (items separated by one blank line):

    [n] source | location (chunk_type)
        text line, indented four spaces

Every text line is indented, so text inside a document can never start a line
that looks like an item header or the closing delimiter of the context block.
Labels are the caller's numbers and are never renumbered. The budget drops
whole items and never cuts inside one, except when the first item alone is
larger than the budget: it is cut at a line boundary and marked.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from .models import ContextItem, PromptRenderError

NO_DOCUMENTS = "(no documents were retrieved)"
TRUNCATED_MARKER = "    [truncated]"
INDENT = "    "


@dataclass(frozen=True)
class FormattedContext:
    text: str
    labels: tuple[int, ...]   # labels of the items included, in the given order
    truncated: bool           # True if any item was dropped or the first item was cut
    dropped: tuple[int, ...] = ()  # labels of the items left out by the budget


def _normalise(text: str) -> list[str]:
    """Unify newlines, expand tabs, strip trailing spaces, collapse runs of blank lines."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4).split("\n")]
    out: list[str] = []
    for line in lines:
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def _fence_for(lines: list[str]) -> str:
    longest = max((len(run) for line in lines for run in re.findall(r"`+", line)), default=0)
    return "`" * max(3, longest + 1)


def _header(item: ContextItem) -> str:
    source = " ".join(item.source.split())
    location = " ".join(item.location.split())
    where = f"{source} | {location}" if location else source
    return f"[{item.label}] {where} ({item.chunk_type})"


def _format_item(item: ContextItem) -> list[str]:
    lines = _normalise(item.text)
    if item.chunk_type == "diagram" and lines:
        fence = _fence_for(lines)
        lines = [fence + "plantuml", *lines, fence]
    return [_header(item), *(INDENT + line if line else "" for line in lines)]


def _cut(lines: list[str], budget: int) -> list[str]:
    """Header plus as many whole lines as fit, then the visible marker."""
    kept = [lines[0]]
    size = len(lines[0]) + 1 + len(TRUNCATED_MARKER)
    for line in lines[1:]:
        if size + len(line) + 1 > budget:
            break
        kept.append(line)
        size += len(line) + 1
    return [*kept, TRUNCATED_MARKER]


def _validate(contexts: Sequence[ContextItem]) -> None:
    seen: set[int] = set()
    for item in contexts:
        if isinstance(item.label, bool) or not isinstance(item.label, int) or item.label < 1:
            raise PromptRenderError(f"context label must be a positive integer, got {item.label!r}")
        if item.label in seen:
            raise PromptRenderError(f"duplicate context label [{item.label}]")
        seen.add(item.label)


def format_context(contexts: Sequence[ContextItem], budget: int) -> FormattedContext:
    _validate(contexts)
    if not contexts:
        return FormattedContext(NO_DOCUMENTS, (), False)
    blocks: list[str] = []
    labels: list[int] = []
    used = 0
    truncated = False
    dropped: tuple[int, ...] = ()
    for index, item in enumerate(contexts):
        lines = _format_item(item)
        block = "\n".join(lines)
        cost = len(block) + (2 if blocks else 0)
        if used + cost <= budget:
            blocks.append(block)
            labels.append(item.label)
            used += cost
            continue
        truncated = True
        if not blocks:  # first item alone exceeds the budget: keep it, cut at a line boundary
            blocks.append("\n".join(_cut(lines, budget)))
            labels.append(item.label)
            index += 1
        dropped = tuple(c.label for c in contexts[index:])
        break
    return FormattedContext("\n\n".join(blocks), tuple(labels), truncated, dropped)
