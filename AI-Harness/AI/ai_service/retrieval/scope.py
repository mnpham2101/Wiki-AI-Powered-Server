import logging
from dataclasses import dataclass

from chromadb.errors import ChromaError

from ai_service.vectorstore.store import CORE_KB_COLLECTION, user_collection_name

log = logging.getLogger("ai.retrieval")


@dataclass(frozen=True)
class ScopedCollection:
    owner_type: str        # "user" | "core"
    owner_id: str          # the user id, or "" for core
    collection: object     # chromadb Collection


def scope_collections(client, user_id: str, embedding_function) -> list[ScopedCollection]:
    """The ONLY collections a query for user_id may touch: its own + core_kb (Knowledge Isolation).

    get_collection, not get_or_create: a search must never create an empty collection."""
    wanted = [("user", user_id, user_collection_name(user_id)), ("core", "", CORE_KB_COLLECTION)]
    scoped = []
    for owner_type, owner_id, name in wanted:
        try:
            col = client.get_collection(name=name, embedding_function=embedding_function)
        except (ValueError, ChromaError):    # not found: ValueError (0.5) / NotFoundError (>=0.6)
            log.info("event=retrieve.collection_missing collection=%s user=%s", name, user_id)
            continue
        scoped.append(ScopedCollection(owner_type, owner_id, col))
    return scoped


def tag(metadata: dict | None, scoped: ScopedCollection, chunk_id: str) -> dict:
    """Owner fields come from the collection that produced the hit, never from stored metadata."""
    return {**(metadata or {}), "chunk_id": chunk_id,
            "owner_type": scoped.owner_type, "owner_id": scoped.owner_id}
