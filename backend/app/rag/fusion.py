"""Reciprocal Rank Fusion: merge ranked lists using ranks only, never scores."""
from __future__ import annotations

from typing import Mapping, Sequence


def rrf(rankings: Mapping[str, Sequence[str]], k: int = 60) -> list[tuple[str, float, tuple[str, ...]]]:
    """Fuse named rankings of `chunk_id`s (best first) into one.

    Each id scores the sum of `1 / (k + rank)` over the rankings containing it
    (rank starts at 1; a repeated id counts once, at its best rank). Returns
    `(chunk_id, score, sources)` best first, `sources` being the names of the
    contributing rankings in the order given. Ties break on `chunk_id`.
    """
    scores: dict[str, float] = {}
    sources: dict[str, list[str]] = {}
    for name, ranking in rankings.items():
        seen: set[str] = set()
        for rank, chunk_id in enumerate(ranking, start=1):
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
            sources.setdefault(chunk_id, []).append(name)
    ordered = sorted(scores, key=lambda cid: (-scores[cid], cid))
    return [(cid, scores[cid], tuple(sources[cid])) for cid in ordered]
