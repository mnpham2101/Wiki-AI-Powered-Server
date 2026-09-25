"""Subtask 4: run structural split, block segmentation and type-specific
chunking end to end and emit uniform `Chunk` records."""
from __future__ import annotations

import re

from ._helpers import TokenCounter, estimate_tokens
from .blocks import Block, segment_blocks
from .models import Chunk, ChunkConfig
from .splitters import chunk_diagram, chunk_table, chunk_text_units
from .structure import DocMeta, MdSection, split_by_structure

_REQUIREMENT_LINE_RE = re.compile(r"^\[(?P<id>[A-Za-z]\w*)\].*⌈\s*$", re.MULTILINE)
_HAS_CONTENT_RE = re.compile(r"\w")


def chunk_markdown(
    markdown: str, config: ChunkConfig | None = None, count_tokens: TokenCounter | None = None,
) -> list[Chunk]:
    """Split the Markdown of one AUTOSAR document into retrieval-ready chunks,
    in document order.

    Sections come from the headings; each section body is cut by type (text,
    table, diagram). `count_tokens` defaults to a ~4-characters-per-token
    estimate; pass a real tokenizer's counting function for exact sizes.
    """
    config = config or ChunkConfig()
    count_tokens = count_tokens or estimate_tokens
    meta, sections = split_by_structure(markdown)
    chunks: list[Chunk] = []
    for section in sections:
        chunks.extend(_chunks_for_section(section, config, count_tokens))
    chunks = _merge_undersized(chunks, config, count_tokens)
    _finalize(chunks, meta, count_tokens)
    return chunks


def _chunks_for_section(section: MdSection, config: ChunkConfig, count_tokens: TokenCounter) -> list[Chunk]:
    chunks: list[Chunk] = []
    for block in segment_blocks(section.body):
        if block.kind == "text":
            chunks.extend(_text_chunks(section, block, config, count_tokens))
        elif block.kind == "table":
            chunks.extend(_table_chunks(section, block, config, count_tokens))
        else:
            chunks.append(_diagram_chunk(section, block, config, count_tokens))
    return chunks


def _text_chunks(section: MdSection, block: Block, config: ChunkConfig, count_tokens: TokenCounter) -> list[Chunk]:
    return [
        Chunk("text", piece.text, section.heading_path, section.number,
              requirement_ids=_requirement_ids(piece.text), overlap_chars=piece.overlap_chars)
        for piece in chunk_text_units(block.units, config, count_tokens)
        if _HAS_CONTENT_RE.search(piece.text)  # drops lone PDF widget glyphs such as "- ▽"
    ]


def _table_chunks(section: MdSection, block: Block, config: ChunkConfig, count_tokens: TokenCounter) -> list[Chunk]:
    return [
        Chunk("table", text, section.heading_path, section.number, caption=block.caption, table_id=block.table_id)
        for text in chunk_table(block, config, count_tokens)
    ]


def _diagram_chunk(section: MdSection, block: Block, config: ChunkConfig, count_tokens: TokenCounter) -> Chunk:
    text, truncated = chunk_diagram(block, config, count_tokens)
    return Chunk("diagram", text, section.heading_path, section.number, caption=block.caption,
                 figure_id=block.figure_id, svg_path=block.svg_path, plantuml=block.plantuml,
                 plantuml_truncated=truncated)


def _requirement_ids(text: str) -> list[str]:
    return [m.group("id") for m in _REQUIREMENT_LINE_RE.finditer(text)]


def _merge_undersized(chunks: list[Chunk], config: ChunkConfig, count_tokens: TokenCounter) -> list[Chunk]:
    """Fold a text chunk under `min_tokens` into the next text chunk when both
    sit under the same parent heading and the result stays within the target.
    Tables, diagrams and parent-heading boundaries are never crossed."""
    merged: list[Chunk] = []
    for chunk in chunks:
        previous = merged[-1] if merged else None
        if previous is not None and _can_merge(previous, chunk, config, count_tokens):
            merged[-1] = _merge_pair(previous, chunk)
        else:
            merged.append(chunk)
    return merged


def _can_merge(first: Chunk, second: Chunk, config: ChunkConfig, count_tokens: TokenCounter) -> bool:
    return (
        first.chunk_type == "text" == second.chunk_type
        and second.overlap_chars == 0
        and count_tokens(first.text) < config.min_tokens
        and first.heading_path[:-1] == second.heading_path[:-1]
        and count_tokens(first.text) + count_tokens(second.text) <= config.target_tokens
    )


def _merge_pair(first: Chunk, second: Chunk) -> Chunk:
    same_section = first.heading_path == second.heading_path
    heading = "" if same_section else f"{'#' * min(len(second.heading_path), 6)} {second.heading_path[-1]}\n\n"
    first.text = f"{first.text}\n\n{heading}{second.text}"
    first.requirement_ids += second.requirement_ids
    if not same_section:
        first.merged_headings += [*second.merged_headings, second.heading_path[-1]]
    return first


def _finalize(chunks: list[Chunk], meta: DocMeta, count_tokens: TokenCounter) -> None:
    for index, chunk in enumerate(chunks):
        chunk.chunk_index = index
        chunk.chunk_id = f"{meta.document_id or 'doc'}:{index:04d}"
        chunk.doc_id = meta.document_id
        chunk.document_title = meta.title
        chunk.release = meta.release
        chunk.status = meta.status
        chunk.entities = list(meta.entities)
        chunk.token_count = count_tokens(chunk.text)
    _link_related(chunks)


def _link_related(chunks: list[Chunk]) -> None:
    """Point each table/diagram chunk at the text chunks next to it in the same
    section, so an answer can pull in the surrounding explanation."""
    for i, chunk in enumerate(chunks):
        if chunk.chunk_type == "text":
            continue
        for j in (i - 1, i + 1):
            if 0 <= j < len(chunks) and chunks[j].chunk_type == "text" \
                    and chunks[j].heading_path == chunk.heading_path:
                chunk.related_chunk_ids.append(chunks[j].chunk_id)
