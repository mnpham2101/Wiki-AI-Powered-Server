"""Indexing service: `Chunk[]` -> embeddings -> vector store."""
from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from typing import Sequence

from app.chunking import Chunk

from .embedder import Embedder, EmbeddingError
from .store import VectorStore, VectorStoreError

DEFAULT_BATCH_SIZE = 64


@dataclass
class IndexReport:
    """What one `index_chunks` call did. `failed_batches` holds
    (first chunk index, error message) for every batch that was not stored."""
    chunks_in: int = 0
    points_written: int = 0
    documents: int = 0
    replaced_points: int = 0  # stale points of the same doc_id removed before writing
    elapsed_seconds: float = 0.0
    failed_batches: list[tuple[int, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.failed_batches


def index_chunks(
    workspace_id: str, chunks: Sequence[Chunk], embedder: Embedder, store: VectorStore,
    *, batch_size: int = DEFAULT_BATCH_SIZE,
) -> IndexReport:
    """Embed each chunk's `embedding_text` and store it in the workspace.

    Idempotent: the points of every `doc_id` present in `chunks` are deleted
    first, so a changed document leaves no stale chunks. A failing batch is
    recorded in the report and does not stop the others; empty input or a chunk
    without `doc_id` raises.
    """
    if not chunks:
        raise ValueError("no chunks to index")
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    missing = [c.chunk_id or f"#{i}" for i, c in enumerate(chunks) if not c.doc_id]
    if missing:  # without a doc_id, re-ingest cannot replace and chunk ids collide across documents
        raise VectorStoreError(f"chunks without doc_id: {', '.join(missing[:3])}")
    started = time.perf_counter()
    report = IndexReport(chunks_in=len(chunks))
    owned = [c if c.workspace_id == workspace_id else replace(c, workspace_id=workspace_id) for c in chunks]

    store.ensure_workspace(workspace_id)
    doc_ids = sorted({c.doc_id for c in owned if c.doc_id})
    report.documents = len(doc_ids)
    for doc_id in doc_ids:
        report.replaced_points += store.delete_document(workspace_id, doc_id)

    for start in range(0, len(owned), batch_size):
        batch = owned[start:start + batch_size]
        try:
            vectors = embedder.embed([c.embedding_text for c in batch])
            report.points_written += store.upsert(workspace_id, batch, vectors)
        except (EmbeddingError, VectorStoreError) as exc:
            report.failed_batches.append((start, str(exc)))
    report.elapsed_seconds = time.perf_counter() - started
    return report
