"""Subtask 2: Scope section text + literal entity name(s)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import fitz

from ._helpers import extract_cover_fields
from .sections import extract_sections

_DOMAIN_SUFFIXES = (
    "Driver",
    "Platform",
    "Architecture",
    "Module",
    "Manager",
    "Interface",
    "Cluster",
    "Stack",
)

_SCOPE_HEADING_RE = re.compile(r"^scope(\s+of(\s+the)?\s+document)?$", re.IGNORECASE)

_SENTENCE_PATTERNS = (
    re.compile(r"specifies requirements on (?:the )?([^.\n]+?)(?:\.|$)", re.IGNORECASE),
    re.compile(r"applies to (?:the )?([^.\n]+?)(?:\.|$)", re.IGNORECASE),
)


@dataclass(frozen=True)
class ScopeInfo:
    heading: str
    text: str
    entities: list[str] = field(default_factory=list)


def extract_scope(doc: fitz.Document) -> ScopeInfo:
    """Locate the Scope section and derive entity name(s) from literal text
    already present in the document (never paraphrased)."""
    section = _find_scope_section(doc)
    if section is None:
        return ScopeInfo(heading="", text="", entities=[])

    scope_text = " ".join(text for _, text in section.blocks)
    title = extract_cover_fields(doc[0].get_text()).get("Document Title", "")

    entities = _entities_from_sentence(scope_text)
    entities.extend(_entities_from_title(title, entities))
    return ScopeInfo(heading=section.title, text=scope_text, entities=entities)


def _find_scope_section(doc: fitz.Document):
    for section in extract_sections(doc):
        if _SCOPE_HEADING_RE.match(section.title.strip()):
            return section
    return None


def _entities_from_sentence(scope_text: str) -> list[str]:
    found = []
    for pattern in _SENTENCE_PATTERNS:
        match = pattern.search(scope_text)
        if match:
            found.append(match.group(1).strip())
    return found


def _entities_from_title(title: str, already_found: list[str]) -> list[str]:
    tags = []
    for word in title.split():
        base = word.strip(",.")
        if base not in _DOMAIN_SUFFIXES:
            continue
        if any(base in entity for entity in already_found):
            continue
        tag = base.lower()
        if tag not in tags:
            tags.append(tag)
    return tags
