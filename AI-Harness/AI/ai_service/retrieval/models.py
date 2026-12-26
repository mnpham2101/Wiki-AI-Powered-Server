from dataclasses import dataclass
from typing import Any

STRATEGIES = ("dense", "sparse")


@dataclass(frozen=True)
class RetrievedChunk:
    content: str
    metadata: dict[str, Any]          # stored metadata + chunk_id; owner fields are set by scope.tag()
    score: float                      # higher is better; meaning depends on the strategy

    def to_dict(self) -> dict[str, Any]:
        return {"content": self.content, "metadata": dict(self.metadata), "score": self.score}


def sort_top_k(hits: list[RetrievedChunk], k: int) -> list[RetrievedChunk]:
    """Merge rule for user + core hits: best score first, chunk_id breaks ties."""
    return sorted(hits, key=lambda h: (-h.score, h.metadata["chunk_id"]))[:k]
