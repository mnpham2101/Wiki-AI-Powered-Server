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
