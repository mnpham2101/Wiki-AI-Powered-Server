"""Subtask 3: turn each block type into chunk text using that type's sizing rule.

Text is packed to a target size with overlap; a table is kept whole or split
by rows with its header repeated; a diagram is a single chunk.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ._helpers import TokenCounter, estimate_tokens
from .blocks import Block, TextUnit
from .models import ChunkConfig

# Coarsest to finest cut points for a unit that is larger than the hard limit.
_SEPARATORS = [(r"\n{2,}", "\n\n"), (r"\n", "\n"), (r"(?<=[.!?])\s+", " "), (r"\s+", " ")]


@dataclass
class TextPiece:
    text: str
    overlap_chars: int = 0  # leading characters repeated from the previous piece


@dataclass
class _Atom:
    text: str
    is_requirement: bool = False


def chunk_text_units(
    units: list[TextUnit], config: ChunkConfig, count_tokens: TokenCounter = estimate_tokens,
) -> list[TextPiece]:
    """Pack text units into pieces of about `config.target_tokens`.

    A unit is never cut unless it alone exceeds `config.max_tokens`; then it is
    cut at blank lines, lines, sentences and finally words. When more than one
    piece results, every piece after the first starts with the trailing
    `config.overlap_ratio` of the previous one.
    """
    atoms = [a for unit in units for a in _atoms_of(unit, config, count_tokens)]
    groups = _pack(atoms, config.target_tokens, count_tokens)
    pieces = [TextPiece("\n\n".join(a.text for a in group)) for group in groups]
    for k in range(1, len(groups)):
        prefix = _overlap_prefix(groups[k - 1], config.overlap_tokens, count_tokens)
        if prefix:
            pieces[k] = TextPiece(f"{prefix}\n\n{pieces[k].text}", len(prefix) + 2)
    return pieces


def chunk_table(block: Block, config: ChunkConfig, count_tokens: TokenCounter = estimate_tokens) -> list[str]:
    """One chunk for a table that fits `config.max_table_tokens`; otherwise row
    groups, each repeating the caption and the header + separator rows."""
    whole = _with_caption(block.caption, block.raw)
    if count_tokens(whole) <= config.max_table_tokens:
        return [whole]
    lines = block.raw.splitlines()
    head, rows = _with_caption(block.caption, "\n".join(lines[:2])), lines[2:]
    return ["\n".join([head, *group]) for group in _row_groups(head, rows, config.max_table_tokens, count_tokens)]


def chunk_diagram(
    block: Block, config: ChunkConfig, count_tokens: TokenCounter = estimate_tokens,
) -> tuple[str, bool]:
    """Chunk text for a diagram: caption + PlantUML when it fits
    `config.max_diagram_tokens`, else caption only. Returns (text, plantuml_truncated);
    the full PlantUML is always kept by the caller in metadata."""
    caption = block.caption or f"Figure {block.figure_id}"
    if not block.plantuml:
        return caption, False
    full = f"{caption}\n\n```plantuml\n{block.plantuml}```"
    if count_tokens(full) <= config.max_diagram_tokens:
        return full, False
    return caption, True


def _with_caption(caption: str, body: str) -> str:
    return f"{caption}\n\n{body}" if caption else body


def _row_groups(head: str, rows: list[str], limit: int, count_tokens: TokenCounter) -> list[list[str]]:
    groups: list[list[str]] = []
    current: list[str] = []
    used = count_tokens(head)
    for row in rows:
        cost = count_tokens(row) + 1
        if current and used + cost > limit:
            groups.append(current)
            current, used = [], count_tokens(head)
        current.append(row)
        used += cost
    if current:
        groups.append(current)
    return groups


def _atoms_of(unit: TextUnit, config: ChunkConfig, count_tokens: TokenCounter) -> list[_Atom]:
    is_requirement = bool(unit.requirement_id)
    return [_Atom(t, is_requirement) for t in _split_oversized(unit.text, config.max_tokens, count_tokens)]


def _split_oversized(text: str, limit: int, count_tokens: TokenCounter) -> list[str]:
    """Return `text` as pieces of at most `limit` tokens, cutting at the
    coarsest boundary that works."""
    if count_tokens(text) <= limit:
        return [text]
    for pattern, joiner in _SEPARATORS:
        parts = [p for p in re.split(pattern, text) if p.strip()]
        if len(parts) > 1:
            return _repack(parts, joiner, limit, count_tokens)
    return _hard_split(text, limit, count_tokens)


def _repack(parts: list[str], joiner: str, limit: int, count_tokens: TokenCounter) -> list[str]:
    out: list[str] = []
    current = ""
    for part in parts:
        for piece in _split_oversized(part, limit, count_tokens):
            candidate = f"{current}{joiner}{piece}" if current else piece
            if current and count_tokens(candidate) > limit:
                out.append(current)
                current = piece
            else:
                current = candidate
    if current:
        out.append(current)
    return out


def _hard_split(text: str, limit: int, count_tokens: TokenCounter) -> list[str]:
    """Last resort for one unbroken token run (e.g. a long URL)."""
    size = max(1, len(text) * limit // max(count_tokens(text), 1))
    return [text[i:i + size] for i in range(0, len(text), size)]


def _pack(atoms: list[_Atom], target: int, count_tokens: TokenCounter) -> list[list[_Atom]]:
    groups: list[list[_Atom]] = []
    current: list[_Atom] = []
    used = 0
    for atom in atoms:
        cost = count_tokens(atom.text) + 1
        if current and used + cost > target:
            groups.append(current)
            current, used = [], 0
        current.append(atom)
        used += cost
    if current:
        groups.append(current)
    return groups


def _overlap_prefix(previous: list[_Atom], tokens: int, count_tokens: TokenCounter) -> str:
    """Trailing whole atoms of the previous piece that fit in `tokens`; if the
    last atom alone is larger, a word-aligned tail of it - except for a
    requirement, which is never quoted partially."""
    taken: list[str] = []
    used = 0
    for atom in reversed(previous):
        cost = count_tokens(atom.text)
        if used + cost > tokens:
            break
        taken.append(atom.text)
        used += cost
    if taken:
        return "\n\n".join(reversed(taken))
    last = previous[-1]
    return "" if last.is_requirement else _tail_for_overlap(last.text, tokens, count_tokens)


def _tail_for_overlap(text: str, tokens: int, count_tokens: TokenCounter) -> str:
    words = text.split()
    tail: list[str] = []
    for word in reversed(words):
        if count_tokens(" ".join([word, *tail])) > tokens:
            break
        tail.insert(0, word)
    return " ".join(tail)
