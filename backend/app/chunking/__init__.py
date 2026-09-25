"""Markdown chunker for the AUTOSAR wiki (TASK-201-a).

Public API — one function per subtask in ../../task_201_a_breakdown.md:
    split_by_structure.
"""
from .structure import DocMeta, MdSection, split_by_structure

__all__ = ["DocMeta", "MdSection", "split_by_structure"]
