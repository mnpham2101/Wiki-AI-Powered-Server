"""BM25 lexical search over a workspace's chunks, cached per workspace."""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from rank_bm25 import BM25Okapi

from app.chunking.models import Chunk

from .filters import matches, validate_filters
from .models import RetrievalConfig
from .ports import VectorIndex
from .tokenizer import tokenize


class _PositiveIdfBm25(BM25Okapi):
    """BM25Okapi with the always-positive IDF `ln(1 + (N-n+0.5)/(n+0.5))`.

    The default rank_bm25 IDF turns negative for terms found in over half of the
    chunks, which misorders small workspaces."""

    def _calc_idf(self, nd):
        for word, freq in nd.items():
            self.idf[word] = math.log(1.0 + (self.corpus_size - freq + 0.5) / (freq + 0.5))
        self.average_idf = sum(self.idf.values()) / len(self.idf) if self.idf else 0.0


def indexed_text(chunk: Chunk) -> str:
    """What is searchable for a chunk: heading path, section number, text,
    caption, requirement IDs and, for diagrams, the PlantUML source (its
    participant and message names). Tables are indexed on their full Markdown."""
    parts = [" ".join(chunk.heading_path), chunk.section_number, chunk.text, chunk.caption]
    if chunk.chunk_type == "diagram":
        parts.append(chunk.plantuml)
    parts.append(" ".join(chunk.requirement_ids))
    return "\n".join(p for p in parts if p)


class Bm25Index:
    def __init__(self, chunks: Sequence[Chunk], bm25: BM25Okapi | None,
                 tokens: list[frozenset[str]]) -> None:
        self._chunks = list(chunks)
        self._bm25 = bm25
        self._tokens = tokens

    @classmethod
    def build(cls, chunks: Sequence[Chunk], k1: float = 1.5, b: float = 0.75) -> "Bm25Index":
        docs = [tokenize(indexed_text(c)) for c in chunks]
        bm25 = _PositiveIdfBm25(docs, k1=k1, b=b) if any(docs) else None
        return cls(chunks, bm25, [frozenset(d) for d in docs])

    def __len__(self) -> int:
        return len(self._chunks)

    def search(self, query: str, k: int, filters: Mapping[str, Any] | None = None
               ) -> list[tuple[Chunk, float]]:
        """Best-first (chunk, score); chunks sharing no term with the query are
        dropped. Ties break on `chunk_id`."""
        validate_filters(filters)
        terms = set(tokenize(query))
        if self._bm25 is None or not terms:
            return []
        scores = self._bm25.get_scores(sorted(terms))
        hits = [(c, float(s)) for c, s, toks in zip(self._chunks, scores, self._tokens)
                if terms & toks and matches(c, filters)]
        hits.sort(key=lambda h: (-h[1], h[0].chunk_id))
        return hits[:k]


def _signature(chunks: Sequence[Chunk]) -> tuple:
    return (len(chunks), frozenset(c.doc_id for c in chunks), frozenset(c.chunk_id for c in chunks))


class Bm25Cache:
    """One `Bm25Index` per workspace, built from `VectorIndex.iter_chunks`.

    The store stays the source of truth: each search reads the workspace's chunk
    list and rebuilds only when its count, `doc_id` set or `chunk_id` set changed
    (re-ingest, delete)."""

    def __init__(self, store: VectorIndex, config: RetrievalConfig | None = None) -> None:
        self._store = store
        self._config = config or RetrievalConfig()
        self._entries: dict[str, tuple[tuple, Bm25Index]] = {}
        self.builds = 0  # how many times an index was (re)built; for tests and logs

    def _index(self, workspace_id: str) -> Bm25Index:
        chunks = list(self._store.iter_chunks(workspace_id))
        sig = _signature(chunks)
        entry = self._entries.get(workspace_id)
        if entry is None or entry[0] != sig:
            index = Bm25Index.build(chunks, self._config.bm25_k1, self._config.bm25_b)
            self._entries[workspace_id] = entry = (sig, index)
            self.builds += 1
        return entry[1]

    def search(self, workspace_id: str, query: str, k: int,
               filters: Mapping[str, Any] | None = None) -> list[tuple[Chunk, float]]:
        return self._index(workspace_id).search(query, k, filters)

    def invalidate(self, workspace_id: str | None = None) -> None:
        if workspace_id is None:
            self._entries.clear()
        else:
            self._entries.pop(workspace_id, None)
