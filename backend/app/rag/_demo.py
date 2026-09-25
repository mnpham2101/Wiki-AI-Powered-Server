"""In-memory index and hashing embedder for `python -m app.rag --demo`.

Stand-ins for TASK-301's store and embedder so the CLI runs with no service,
key or model. The hashed bag-of-words "embedding" only matches shared words,
so it demonstrates the pipeline, not real semantic search.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Any, Iterator, Mapping, Sequence

from app.chunking.models import Chunk

from .filters import matches
from .tokenizer import tokenize

DIM = 128


class HashingEmbedder:
    dim = DIM

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * DIM
            for token in tokenize(text, parts=False):
                vec[int(hashlib.md5(token.encode()).hexdigest(), 16) % DIM] += 1.0
            out.append(vec)
        return out


@dataclass(frozen=True)
class _Hit:
    chunk: Chunk
    score: float


class InMemoryIndex:
    def __init__(self, embedder: HashingEmbedder | None = None) -> None:
        self.embedder = embedder or HashingEmbedder()
        self._rows: dict[str, list[tuple[Chunk, list[float]]]] = {}

    def add(self, workspace_id: str, chunks: Sequence[Chunk]) -> None:
        vectors = self.embedder.embed([c.embedding_text for c in chunks])
        self._rows.setdefault(workspace_id, []).extend(zip(chunks, vectors))

    def search(self, workspace_id: str, vector: Sequence[float], k: int,
               filters: Mapping[str, Any] | None = None) -> list[_Hit]:
        norm_q = math.sqrt(sum(x * x for x in vector)) or 1.0
        hits = []
        for chunk, vec in self._rows.get(workspace_id, []):
            if matches(chunk, filters):
                norm_v = math.sqrt(sum(x * x for x in vec)) or 1.0
                hits.append(_Hit(chunk, sum(a * b for a, b in zip(vector, vec)) / (norm_q * norm_v)))
        hits.sort(key=lambda h: (-h.score, h.chunk.chunk_id))
        return hits[:k]

    def iter_chunks(self, workspace_id: str, filters: Mapping[str, Any] | None = None) -> Iterator[Chunk]:
        return (c for c, _ in list(self._rows.get(workspace_id, [])) if matches(c, filters))


def demo_index(workspace_id: str = "demo") -> InMemoryIndex:
    def chunk(cid: str, text: str, path: list[str], **kw: Any) -> Chunk:
        return Chunk(chunk_type=kw.pop("chunk_type", "text"), text=text, heading_path=path, chunk_id=cid,
                     doc_id=kw.pop("doc_id", "demo-doc"), workspace_id=workspace_id, **kw)

    index = InMemoryIndex()
    index.add(workspace_id, [
        chunk("demo-1", "The watchdog manager shall supervise the alive status of each monitored entity.",
              ["Watchdog", "Supervision"], requirement_ids=["SRS_BSW_00003"]),
        chunk("demo-2", "The operating system shall provide a cyclic scheduler for tasks. [SRS_BSW_00007]",
              ["Operating System", "Scheduling"], requirement_ids=["SRS_BSW_00007"]),
        chunk("demo-3", "| Signal | Period |\n| --- | --- |\n| EngineSpeed | 10ms |\n| VehicleSpeed | 20ms |",
              ["Signals"], chunk_type="table", caption="Signal periods"),
        chunk("demo-4", "Startup sequence", ["ECU State Manager"], chunk_type="diagram",
              caption="Wakeup flow", plantuml="@startuml\nBswM -> EcuM: RequestRun\n@enduml"),
        chunk("demo-5", "See section 5.2.1 for error handling and diagnostic event reporting.",
              ["Diagnostics"], section_number="5.2.1"),
    ])
    return index
