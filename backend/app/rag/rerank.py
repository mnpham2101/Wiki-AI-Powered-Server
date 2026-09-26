"""Rerankers: reorder the fused shortlist by query-chunk relevance.

`LexicalReranker` is the dependency-free default. `CrossEncoderReranker` is an
optional model-based one; `sentence-transformers` is imported only when it is
constructed and is not in requirements.txt.
"""
from __future__ import annotations

import re
from typing import Any, Protocol, Sequence

from .models import RetrievedChunk
from .tokenizer import tokenize

_STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how in is it of on or shall that "
    "the this to what when where which who why with".split()
)
_ID_LIKE = re.compile(r"_|\d")  # tokens holding an underscore or a digit act as identifiers


class Reranker(Protocol):
    def rerank(self, query: str, candidates: Sequence[RetrievedChunk], top_k: int) -> list[RetrievedChunk]: ...


def _reranked(candidate: RetrievedChunk, score: float) -> RetrievedChunk:
    return RetrievedChunk(candidate.chunk, score, candidate.sources)


def _text(candidate: RetrievedChunk) -> str:
    chunk = candidate.chunk
    return f"{' > '.join(chunk.heading_path)}\n{chunk.text}"


class NoopReranker:
    """Keeps the fused order and scores."""

    def rerank(self, query: str, candidates: Sequence[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
        return list(candidates[:top_k])


class LexicalReranker:
    """Score = query-term coverage (0..1) + share of ID-like query tokens found (0..1)
    + 0.5 if the whole query appears as a phrase. Deterministic; ties keep the input order."""

    def rerank(self, query: str, candidates: Sequence[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
        terms = {t for t in tokenize(query, parts=False) if t not in _STOPWORDS}
        ids = {t for t in terms if _ID_LIKE.search(t)}
        phrase = " ".join(tokenize(query, parts=False))
        scored = []
        for cand in candidates:
            tokens = tokenize(_text(cand), parts=False)
            present = set(tokens)
            score = 0.0
            if terms:
                score += len(terms & present) / len(terms)
            if ids:
                score += len(ids & present) / len(ids)
            if phrase and phrase in " ".join(tokens):
                score += 0.5
            scored.append(_reranked(cand, score))
        return sorted(scored, key=lambda c: -c.score)[:top_k]  # stable sort


class CrossEncoderReranker:
    """Cross-encoder reranking (e.g. `BAAI/bge-reranker-base`). Optional: needs
    `pip install sentence-transformers` and downloads the model on first use.
    A preloaded `model` (anything with `predict(pairs)`) may be injected."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-base", model: Any = None) -> None:
        if model is None:
            try:
                from sentence_transformers import CrossEncoder
            except ImportError as exc:
                raise ImportError(
                    "CrossEncoderReranker needs sentence-transformers (pip install sentence-transformers)"
                ) from exc
            model = CrossEncoder(model_name)
        self._model = model

    def rerank(self, query: str, candidates: Sequence[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
        if not candidates:
            return []
        scores = self._model.predict([(query, _text(c)) for c in candidates])
        scored = [_reranked(c, float(s)) for c, s in zip(candidates, scores)]
        return sorted(scored, key=lambda c: -c.score)[:top_k]
