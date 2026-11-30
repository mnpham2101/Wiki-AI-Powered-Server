"""Metadata filters applied in memory, with the same keys as the vector store."""
from __future__ import annotations

from typing import Any, Mapping

from app.chunking.models import Chunk

FILTER_KEYS = ("doc_id", "chunk_type", "process_id", "requirement_ids")


def validate_filters(filters: Mapping[str, Any] | None) -> None:
    unknown = set(filters or {}) - set(FILTER_KEYS)
    if unknown:
        raise ValueError(f"unsupported filter key(s) {sorted(unknown)}; use {list(FILTER_KEYS)}")


def _as_list(value: Any) -> list:
    return list(value) if isinstance(value, (list, tuple, set, frozenset)) else [value]


def matches(chunk: Chunk, filters: Mapping[str, Any] | None) -> bool:
    """Scalar keys match on equality (or membership in a list of values);
    `requirement_ids` matches when the chunk mentions any wanted ID."""
    for key, want in (filters or {}).items():
        if key == "requirement_ids":
            if not set(_as_list(want)) & set(chunk.requirement_ids):
                return False
        elif getattr(chunk, key) not in _as_list(want):
            return False
    return True
