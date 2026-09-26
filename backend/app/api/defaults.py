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
    """Ingestor over `ingest_document` (parse, chunk, tag).

    Wave 3 wraps it to also embed and store the chunks (TASK-301
    `index_chunks`); until then uploads are parsed and validated only.
    """

    def ingest(self, path: Path, workspace_id: str, process_id: str) -> IngestionResult:
        result = ingest_document(path, workspace_id, process_id)
        # Citations should show the file the user uploaded, not the stored name.
        original = _STORED_PREFIX.sub("", path.name)
        result.source_filename = original
        for chunk in result.chunks:
            chunk.source_filename = original
        return result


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


def build_default_deps(settings: Settings | None = None) -> Deps:
    """Real wiring. Retriever and prompt renderer stay unwired until TASK-302
    and TASK-304 are merged; the query endpoint then answers 503."""
    settings = settings or Settings.from_env()
    llm = OpenAILLM(settings.openai_api_key, settings.llm_model) if settings.openai_api_key else None
    return Deps(settings=settings, ingestor=DocumentIngestor(), llm=llm)
