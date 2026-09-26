"""In-memory fakes for the store and the embedder (no network, no models)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterator, Mapping, Sequence

import pytest

from app.chunking.models import Chunk

# The fake "model" understands meaning through concepts and ignores identifiers,
# like a real embedding blurs `SRS_BSW_00003`. Words of one concept share a dimension.
CONCEPTS = [
    {"watchdog", "supervise", "supervised", "supervision", "monitor", "monitored", "monitoring"},
    {"memory", "nvm", "storage", "persist", "persistent"},
    {"schedule", "scheduler", "task", "tasks", "os"},
    {"communication", "bus", "can", "message", "messages"},
]


class FakeEmbedder:
    dim = len(CONCEPTS) + 1

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out = []
        for text in texts:
            words = [w.strip(".,;:?![]()").lower() for w in text.split()]
            vec = [float(sum(w in concept for w in words)) for concept in CONCEPTS]
            vec.append(0.01)  # keeps every vector non-zero
            out.append(vec)
        return out


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


def matches(chunk: Chunk, filters: Mapping[str, Any] | None) -> bool:
    for key, want in (filters or {}).items():
        have = getattr(chunk, key)
        if isinstance(have, list):
            wants = want if isinstance(want, (list, tuple, set)) else [want]
            if not any(w in have for w in wants):
                return False
        elif have != want:
            return False
    return True


class FakeIndex:
    """Satisfies `VectorIndex`; embeds chunk `embedding_text` with the fake model."""

    def __init__(self, embedder: FakeEmbedder | None = None) -> None:
        self.embedder = embedder or FakeEmbedder()
        self._data: dict[str, list[tuple[Chunk, list[float]]]] = {}
        self.iter_calls = 0
        self.search_calls: list[dict] = []

    def add(self, workspace_id: str, chunks: Sequence[Chunk]) -> None:
        vectors = self.embedder.embed([c.embedding_text for c in chunks])
        self._data.setdefault(workspace_id, []).extend(zip(chunks, vectors))

    def remove_document(self, workspace_id: str, doc_id: str) -> None:
        rows = self._data.get(workspace_id, [])
        self._data[workspace_id] = [(c, v) for c, v in rows if c.doc_id != doc_id]

    def search(self, workspace_id, vector, k, filters=None):
        self.search_calls.append({"workspace_id": workspace_id, "filters": filters})
        hits = [Hit(c, _cosine(vector, v)) for c, v in self._data.get(workspace_id, [])
                if matches(c, filters)]
        hits.sort(key=lambda h: (-h.score, h.chunk.chunk_id))
        return hits[:k]

    def iter_chunks(self, workspace_id, filters=None) -> Iterator[Chunk]:
        self.iter_calls += 1
        return (c for c, _ in list(self._data.get(workspace_id, [])) if matches(c, filters))


def make_chunk(chunk_id: str, text: str, *, doc_id: str = "d1", chunk_type: str = "text",
               heading_path: list[str] | None = None, requirement_ids: list[str] | None = None,
               workspace_id: str = "ws", **extra) -> Chunk:
    return Chunk(chunk_type=chunk_type, text=text, heading_path=heading_path or ["Doc"],
                 chunk_id=chunk_id, doc_id=doc_id, requirement_ids=requirement_ids or [],
                 workspace_id=workspace_id, **extra)


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def index(embedder) -> FakeIndex:
    return FakeIndex(embedder)
