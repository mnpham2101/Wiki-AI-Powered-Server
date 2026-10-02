"""In-memory fakes for the API ports."""
from __future__ import annotations

import asyncio

from app.api.defaults import DocumentIngestor


def on_event_loop() -> bool:
    """True when called from a thread that runs an asyncio loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


class FakeIngestor:
    """Runs the real `ingest_document` and 'stores' the chunks in memory."""

    def __init__(self, error: Exception | None = None) -> None:
        self.store: dict[str, list] = {}
        self.calls: list[tuple] = []
        self.loop_flags: list[bool] = []
        self.error = error
        self._real = DocumentIngestor()

    def ingest(self, path, workspace_id, process_id):
        self.loop_flags.append(on_event_loop())
        self.calls.append((path, workspace_id, process_id))
        if self.error:
            raise self.error
        result = self._real.ingest(path, workspace_id, process_id)
        self.store.setdefault(workspace_id, []).extend(result.chunks)
        return result


MARKDOWN = b"""# Braking Spec

## 1 Scope

The brake controller shall release pressure within 50 ms.

## 2 Limits

The controller shall report faults on the CAN bus.
"""


def make_chunk(i: int, **kw):
    from app.chunking import Chunk

    fields = dict(
        chunk_type="text",
        text=f"Evidence {i}.",
        heading_path=["Spec", f"{i} Section"],
        doc_id="doc1",
        source_filename="spec.md",
    )
    return Chunk(**{**fields, **kw})


class FakeRetriever:
    def __init__(self, chunks=()):
        self.chunks = list(chunks)
        self.calls: list[tuple] = []
        self.loop_flags: list[bool] = []

    def retrieve(self, workspace_id, query, k=5, filters=None):
        from app.api.ports import RetrievedChunk

        self.loop_flags.append(on_event_loop())
        self.calls.append((workspace_id, query, k, filters))
        return [RetrievedChunk(c, score=round(1 - 0.1 * i, 2), sources=("vector",)) for i, c in enumerate(self.chunks)]


class FakeRenderer:
    def __init__(self):
        self.calls: list[dict] = []

    def render(self, name, *, question, contexts, process_id=None, version=None):
        from app.api.ports import ChatMessage

        self.calls.append(dict(name=name, question=question, contexts=list(contexts), process_id=process_id))
        return [ChatMessage("system", f"mode={name}"), ChatMessage("user", question)]


class FakeReviewFinalizer:
    """Records `finalize()` calls instead of really embedding, for document
    review approve tests (tests/api/test_document_reviews.py)."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[tuple] = []

    def finalize(self, workspace_id, chunks):
        self.calls.append((workspace_id, list(chunks)))
        if self.error:
            raise self.error


class FakeLLM:
    def __init__(self, answer="Answer [1] [2].", error: Exception | None = None):
        self.answer, self.error = answer, error
        self.calls: list[tuple] = []
        self.loop_flags: list[bool] = []

    def complete(self, messages, *, timeout):
        self.loop_flags.append(on_event_loop())
        self.calls.append((list(messages), timeout))
        if self.error:
            raise self.error
        return self.answer


class FakeWorkspaceStore:
    """In-memory WorkspaceStore (TASK-402): a chunk count per workspace plus
    which workspaces were deleted."""

    def __init__(self, counts: dict[str, int] | None = None, error: Exception | None = None) -> None:
        self.counts = dict(counts or {})
        self.deleted: list[str] = []
        self.error = error

    def count(self, workspace_id: str) -> int:
        if self.error:
            raise self.error
        return self.counts.get(workspace_id, 0)

    def delete_workspace(self, workspace_id: str) -> None:
        if self.error:
            raise self.error
        self.deleted.append(workspace_id)
        self.counts.pop(workspace_id, None)
