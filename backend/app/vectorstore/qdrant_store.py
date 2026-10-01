"""Qdrant implementation of `VectorStore`: one collection per workspace."""
from __future__ import annotations

import re
import threading
import uuid
import warnings
from dataclasses import asdict
from typing import Any, Iterator, Mapping, Sequence

from qdrant_client import QdrantClient, models

from app.chunking import Chunk

from .store import FILTER_KEYS, ScoredChunk, VectorStoreError

_WORKSPACE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_POINT_NAMESPACE = uuid.UUID("6f0a3c1e-51c5-4b8e-9b0e-2b7a1c1d7301")
_SCROLL_PAGE = 256


def collection_name(workspace_id: str) -> str:
    if not _WORKSPACE_ID_RE.match(workspace_id or ""):
        raise VectorStoreError(f"invalid workspace_id {workspace_id!r}")
    return f"ws_{workspace_id}"


def point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(_POINT_NAMESPACE, chunk_id))


class QdrantStore:
    """`VectorStore` over Qdrant with Thread-Safe client management."""

    def __init__(self, dim: int, path: str | None = ":memory:", *, client: QdrantClient | None = None) -> None:
        self.dim = dim
        self.path = path
        self._custom_client = client
        self._local = threading.local()  # Quản lý client riêng biệt cho từng Thread
        self._shared_memory_client: QdrantClient | None = None

    @property
    def client(self) -> QdrantClient:
        """Use one shared in-memory database for ':memory:' so the same workspace is visible across threads."""
        if self._custom_client is not None:
            return self._custom_client
        if self.path == ":memory:":
            if self._shared_memory_client is None:
                self._shared_memory_client = QdrantClient(":memory:")
            return self._shared_memory_client
        if not hasattr(self._local, "client"):
            self._local.client = QdrantClient(path=self.path)
        return self._local.client

    # -- workspaces ---------------------------------------------------------
    def ensure_workspace(self, workspace_id: str) -> None:
        name = collection_name(workspace_id)
        if self.client.collection_exists(name):
            self._check_dim(name)
            return
        self.client.create_collection(
            name, vectors_config=models.VectorParams(size=self.dim, distance=models.Distance.COSINE)
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            for key in FILTER_KEYS:
                self.client.create_payload_index(name, key, field_schema=models.PayloadSchemaType.KEYWORD)

    def list_workspaces(self) -> list[str]:
        names = (c.name for c in self.client.get_collections().collections)
        return sorted(n[len("ws_") :] for n in names if n.startswith("ws_"))

    def delete_workspace(self, workspace_id: str) -> None:
        self.client.delete_collection(collection_name(workspace_id))

    def _exists(self, workspace_id: str) -> str | None:
        name = collection_name(workspace_id)
        return name if self.client.collection_exists(name) else None

    def _check_dim(self, name: str) -> None:
        size = self.client.get_collection(name).config.params.vectors.size
        if size != self.dim:
            raise VectorStoreError(
                f"collection {name!r} has {size} dimensions, expected {self.dim}; re-index the workspace before use"
            )

    # -- writes -------------------------------------------------------------
    def upsert(self, workspace_id: str, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> int:
        if len(chunks) != len(vectors):
            raise VectorStoreError(f"{len(chunks)} chunks but {len(vectors)} vectors")
        if not chunks:
            return 0
        for chunk, vector in zip(chunks, vectors):
            if not chunk.chunk_id:
                raise VectorStoreError("chunk has no chunk_id")
            if len(vector) != self.dim:
                raise VectorStoreError(
                    f"vector for {chunk.chunk_id} has {len(vector)} dimensions, expected {self.dim}"
                )
        self.ensure_workspace(workspace_id)
        points = [
            models.PointStruct(id=point_id(c.chunk_id), vector=list(v), payload=asdict(c))
            for c, v in zip(chunks, vectors)
        ]
        self.client.upsert(collection_name(workspace_id), points=points)
        return len(points)

    def delete_document(self, workspace_id: str, doc_id: str) -> int:
        name = self._exists(workspace_id)
        if name is None:
            return 0
        flt = _to_filter({"doc_id": doc_id})
        removed = self.client.count(name, count_filter=flt, exact=True).count
        if removed:
            self.client.delete(name, points_selector=models.FilterSelector(filter=flt))
        return removed

    # -- reads --------------------------------------------------------------
    def count(self, workspace_id: str) -> int:
        name = self._exists(workspace_id)
        return self.client.count(name, exact=True).count if name else 0

    def search(
        self,
        workspace_id: str,
        vector: Sequence[float],
        k: int,
        filters: Mapping[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        if k < 1:
            raise VectorStoreError("k must be >= 1")
        if len(vector) != self.dim:
            raise VectorStoreError(f"query vector has {len(vector)} dimensions, expected {self.dim}")
        flt = _to_filter(filters)
        name = self._exists(workspace_id)
        if name is None:
            return []
        response = self.client.query_points(
            name, query=list(vector), query_filter=flt, limit=k, with_payload=True
        )
        return [ScoredChunk(chunk_from_payload(p.payload), float(p.score)) for p in response.points]

    def iter_chunks(self, workspace_id: str, filters: Mapping[str, Any] | None = None) -> Iterator[Chunk]:
        name = self._exists(workspace_id)
        flt = _to_filter(filters)
        if name is None:
            return
        offset = None
        while True:
            records, offset = self.client.scroll(
                name, scroll_filter=flt, limit=_SCROLL_PAGE, offset=offset, with_payload=True, with_vectors=False
            )
            for record in records:
                yield chunk_from_payload(record.payload)
            if offset is None:
                return


def chunk_from_payload(payload: Mapping[str, Any]) -> Chunk:
    return Chunk(**payload)


def _to_filter(filters: Mapping[str, Any] | None) -> models.Filter | None:
    if not filters:
        return None
    must = []
    for key, value in filters.items():
        if key not in FILTER_KEYS:
            raise VectorStoreError(f"unknown filter key {key!r}; allowed: {', '.join(FILTER_KEYS)}")
        match = (
            models.MatchAny(any=list(value))
            if isinstance(value, (list, tuple, set))
            else models.MatchValue(value=value)
        )
        must.append(models.FieldCondition(key=key, match=match))
    return models.Filter(must=must)