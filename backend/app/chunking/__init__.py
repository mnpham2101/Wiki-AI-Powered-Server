"""Markdown chunker for the AUTOSAR wiki (TASK-201-a).

Public API — one function per subtask in ../../task_201_a_breakdown.md:
    split_by_structure, segment_blocks, chunk_text_units, chunk_table,
    chunk_diagram.
"""
from .blocks import Block, TextUnit, segment_blocks
from .models import Chunk, ChunkConfig
from .splitters import TextPiece, chunk_diagram, chunk_table, chunk_text_units
from .structure import DocMeta, MdSection, split_by_structure

__all__ = [
    "DocMeta", "MdSection", "split_by_structure", "Block", "TextUnit", "segment_blocks",
    "Chunk", "ChunkConfig", "TextPiece", "chunk_text_units", "chunk_table", "chunk_diagram",
]
