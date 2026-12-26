import logging
from pathlib import Path

import chromadb
from chromadb.api import ClientAPI

from ai_service.config import get_settings

log = logging.getLogger("ai.vectorstore")


def connect(path: Path | str | None = None, *, in_memory: bool = False) -> ClientAPI:
    """Chroma §1.2. PersistentClient by default (D6); EphemeralClient only for throwaway experiments."""
    if in_memory:
        log.info("event=chroma.connected mode=memory")
        return chromadb.EphemeralClient()
    folder = Path(path) if path else get_settings().chroma_path
    folder.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(folder))
    log.info("event=chroma.connected mode=persistent path=%s", folder)
    return client
