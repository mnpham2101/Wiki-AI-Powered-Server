"""Faithful parser for local AUTOSAR PDF documents (TASK-201).

Public API — one function per subtask in ../../../task_201_breakdown.md:
    extract_version, extract_scope, extract_diagrams, diagram_to_plantuml,
    diagram_to_svg, extract_sections, build_markdown.
"""
from .diagrams import DiagramInfo, diagram_to_plantuml, diagram_to_svg, extract_diagrams
from .markdown_builder import build_markdown
from .scope import ScopeInfo, extract_scope
from .sections import Section, extract_sections
from .version import VersionInfo, extract_version

__all__ = [
    "VersionInfo",
    "extract_version",
    "ScopeInfo",
    "extract_scope",
    "DiagramInfo",
    "extract_diagrams",
    "diagram_to_plantuml",
    "diagram_to_svg",
    "Section",
    "extract_sections",
    "build_markdown",
]
