"""What the API needs from its collaborators (TASK-303).

Ports are declared by the consumer; providers (TASK-302 retriever, TASK-304
prompt registry, TASK-301/202 ingestion) satisfy them structurally. Until those
packages are merged, the value shapes are declared here identically to
phase3_plan.md and nothing outside `app.chunking` / `app.ingestion` is imported.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.chunking import Chunk
from app.ingestion import IngestionResult


class LLMError(Exception):
    """The LLM provider failed: rate limit, 5xx, connection error, timeout or
    an empty completion. Details are logged, never returned to the client."""


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: Chunk
    score: float  # final score after rerank, higher is better
    sources: tuple[str, ...] = ()  # which retrievers found it: "vector", "bm25"


@dataclass(frozen=True)
class ContextItem:
    label: int  # the [n] the model must cite
    source: str  # file name / document title
    location: str  # heading path, "A > B > C"
    chunk_type: str  # "text" | "table" | "diagram"
    text: str


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "system" | "user"
    content: str


class Retriever(Protocol):
    def retrieve(
        self, workspace_id: str, query: str, k: int = 5, filters: Mapping[str, Any] | None = None
    ) -> list[RetrievedChunk]: ...


class PromptRenderer(Protocol):
    def render(
        self,
        name: str,
        *,
        question: str,
        contexts: Sequence[ContextItem],
        process_id: str | None = None,
        version: str | None = None,
    ) -> list[ChatMessage]: ...


class Ingestor(Protocol):
    def ingest(self, path: Path, workspace_id: str, process_id: str) -> IngestionResult: ...


class LLMClient(Protocol):
    def complete(self, messages: Sequence[ChatMessage], *, timeout: float) -> str: ...


class WorkspaceStore(Protocol):
    """The subset of TASK-301's `VectorStore` that workspace management needs
    (TASK-402): an optional stat and best-effort cleanup, never required to
    list, create or delete a workspace's files."""

    def count(self, workspace_id: str) -> int: ...
    def delete_workspace(self, workspace_id: str) -> None: ...
