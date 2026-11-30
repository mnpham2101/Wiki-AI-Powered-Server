"""Default adapters and wiring used when `create_app()` gets no explicit deps.

Nothing here opens a database, needs a key or touches the network at import
time: the OpenAI client is built on the first call.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from pathlib import Path

from app.ingestion import IngestionResult, ingest_document

from .deps import Deps, Settings
from .ports import ChatMessage, LLMError

log = logging.getLogger(__name__)
_STORED_PREFIX = re.compile(r"^[0-9a-f]{32}__")  # added by storage.save_upload


class DocumentIngestor:
    """Ingestor over `ingest_document` (parse, chunk, tag); parses and validates only."""

    def ingest(self, path: Path, workspace_id: str, process_id: str) -> IngestionResult:
        result = ingest_document(path, workspace_id, process_id)
        # Citations should show the file the user uploaded, not the stored name.
        original = _STORED_PREFIX.sub("", path.name)
        result.source_filename = original
        for chunk in result.chunks:
            chunk.source_filename = original
        return result


class IndexingIngestor(DocumentIngestor):
    """Parse, chunk and tag, then embed and store the chunks (TASK-301 `index_chunks`).

    The embedder and store default to the process-wide providers, resolved on
    the first upload so importing `app.main` opens no database and needs no key.
    """

    def __init__(self, embedder=None, store=None) -> None:
        self._embedder, self._store = embedder, store

    def ingest(self, path: Path, workspace_id: str, process_id: str) -> IngestionResult:
        from app.vectorstore import get_embedder, get_store, index_chunks

        result = super().ingest(path, workspace_id, process_id)
        index_chunks(workspace_id, result.chunks, self._embedder or get_embedder(), self._store or get_store())
        return result


class ReviewFinalizer:
    """Embeds and stores a document review's chunks once a human approves it
    (`app.review.routes`). The only place embedding happens now: `upload()`
    stops at `DocumentIngestor` (parse + chunk, no embed), so nothing reaches
    the vector store without going through this - and unlike the old
    `IndexingIngestor`, a failed batch is not swallowed: `index_chunks`'s
    report is checked and a failure raises `EmbeddingError` (-> a clean 503).
    """

    def __init__(self, embedder=None, store=None) -> None:
        self._embedder, self._store = embedder, store

    def finalize(self, workspace_id: str, chunks):
        from app.vectorstore import EmbeddingError, get_embedder, get_store, index_chunks

        report = index_chunks(workspace_id, chunks, self._embedder or get_embedder(), self._store or get_store())
        if not report.ok:
            reasons = "; ".join(f"batch@{i}: {msg}" for i, msg in report.failed_batches[:3])
            raise EmbeddingError(f"{len(report.failed_batches)} batch(es) failed to embed: {reasons}")
        return report


class LazyRetriever:
    """Retriever over TASK-302's hybrid retriever, built on the first query."""

    def __init__(self, embedder=None, store=None) -> None:
        self._embedder, self._store, self._retriever = embedder, store, None

    def retrieve(self, workspace_id, query, k=5, filters=None):
        if self._retriever is None:
            from app.rag import build_retriever
            from app.vectorstore import get_embedder, get_store

            self._retriever = build_retriever(self._store or get_store(), self._embedder or get_embedder())
        return self._retriever.retrieve(workspace_id, query, k, filters)


class LazyRenderer:
    """PromptRenderer over TASK-304's registry, loaded on the first render."""

    def __init__(self, registry=None) -> None:
        self._registry = registry

    def render(self, name, **kwargs):
        if self._registry is None:
            from app.prompts import default_registry

            self._registry = default_registry()
        return self._registry.render(name, **kwargs)


class LazyWorkspaceStore:
    """WorkspaceStore over TASK-301's `VectorStore`, built on the first call
    (TASK-402). Keeps `app.vectorstore` unimported until a workspace endpoint
    actually needs the chunk count or a delete."""

    def __init__(self, store=None) -> None:
        self._store = store

    def _resolve(self):
        if self._store is None:
            from app.vectorstore import get_store

            self._store = get_store()
        return self._store

    def count(self, workspace_id: str) -> int:
        return self._resolve().count(workspace_id)

    def delete_workspace(self, workspace_id: str) -> None:
        self._resolve().delete_workspace(workspace_id)


class OpenAILLM:
    """LLMClient over the OpenAI chat completions API; failures become LLMError."""

    def __init__(self, api_key: str, model: str) -> None:
        self._api_key, self._model = api_key, model
        self._client = None

    def complete(self, messages: Sequence[ChatMessage], *, timeout: float) -> str:
        try:
            if self._client is None:
                from openai import OpenAI  # lazy: importing app.main must not need the SDK

                self._client = OpenAI(api_key=self._api_key)
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
                timeout=timeout,
            )
            text = response.choices[0].message.content
        except Exception as exc:
            log.error("LLM call failed: %s: %s", type(exc).__name__, exc)
            raise LLMError(type(exc).__name__) from exc
        if not text or not text.strip():
            raise LLMError("empty completion")
        return text

    def stream(self, messages: Sequence[ChatMessage], *, timeout: float):
        """Yield chunks from the OpenAI streaming chat completions endpoint."""
        try:
            if self._client is None:
                from openai import OpenAI

                self._client = OpenAI(api_key=self._api_key)
            stream = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
                timeout=timeout,
                stream=True,
            )
            for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
        except Exception as exc:
            log.error("LLM stream failed: %s: %s", type(exc).__name__, exc)
            raise LLMError(type(exc).__name__) from exc


class GeminiLLM:
    """LLMClient over the Google Gemini API; failures become LLMError."""

    def __init__(self, api_key: str, model: str) -> None:
        self._api_key, self._model = api_key, model
        self._client = None

    def complete(self, messages: Sequence[ChatMessage], *, timeout: float) -> str:
        try:
            if self._client is None:
                import google.generativeai as genai

                genai.configure(api_key=self._api_key)
                self._client = genai.GenerativeModel(self._model)
            prompt = "\n".join(f"{m.role}: {m.content}" for m in messages)
            response = self._client.generate_content(prompt)
            text = getattr(response, "text", None) or ""
        except Exception as exc:
            log.error("Gemini LLM call failed: %s: %s", type(exc).__name__, exc)
            raise LLMError(type(exc).__name__) from exc
        if not text or not text.strip():
            raise LLMError("empty completion")
        return text

    def stream(self, messages: Sequence[ChatMessage], *, timeout: float):
        """Yield streamed text from Gemini when the SDK supports it."""
        try:
            if self._client is None:
                import google.generativeai as genai

                genai.configure(api_key=self._api_key)
                self._client = genai.GenerativeModel(self._model)
            prompt = "\n".join(f"{m.role}: {m.content}" for m in messages)
            try:
                iterator = self._client.generate_content(prompt, stream=True)
            except TypeError:
                iterator = None
            if iterator is None:
                yield self.complete(messages, timeout=timeout)
                return
            for part in iterator:
                text = getattr(part, "text", None)
                if text:
                    yield text
        except Exception as exc:
            log.error("Gemini LLM stream failed: %s: %s", type(exc).__name__, exc)
            raise LLMError(type(exc).__name__) from exc


def _has_valid_openai_key(value: str | None) -> bool:
    if value is None:
        return False
    key = value.strip()
    return bool(key) and (key.startswith("sk-") or key.startswith("openai_") or "openai" in key.lower() or len(key) >= 1)


def _has_valid_gemini_key(value: str | None) -> bool:
    if value is None:
        return False
    key = value.strip()
    return bool(key) and (key.startswith(("AIza", "AQ.")) or "gemini" in key.lower() or len(key) >= 1)


def build_default_deps(settings: Settings | None = None) -> Deps:
    """Real wiring: parse+chunk on upload (embedding waits for review
    approval - see `ReviewFinalizer`), hybrid retrieval, the prompt registry.
    Picks the first valid provider in order: Gemini, OpenAI, then offline fallback.
    """
    settings = settings or Settings.from_env()
    api_key = settings.openai_api_key.strip() if settings.openai_api_key else ""
    gemini_key = settings.gemini_api_key.strip() if settings.gemini_api_key else ""
    llm = None
    if _has_valid_gemini_key(gemini_key):
        llm = GeminiLLM(gemini_key, settings.llm_model)
    elif _has_valid_openai_key(api_key):
        llm = OpenAILLM(api_key, settings.llm_model)
    # ingestor=DocumentIngestor(): parse + chunk only, no embed - upload no
    # longer indexes a document straight away (see ReviewFinalizer above);
    # it waits for a human to approve its app.review.DocumentReview.
    return Deps(settings=settings, ingestor=DocumentIngestor(), retriever=LazyRetriever(),
                renderer=LazyRenderer(), llm=llm, store=LazyWorkspaceStore())
