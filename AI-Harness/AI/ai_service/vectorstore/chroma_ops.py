import logging

from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection

from ai_service.llm.client import get_chroma_embedding_function

log = logging.getLogger("ai.vectorstore")
COSINE = {"hnsw": {"space": "cosine"}}   # Chroma §1.3: matches the OpenAI embeddings notes


def open_collection(client: ClientAPI, name: str, embedding_function=None) -> Collection:
    """get_or_create_collection: safe to call on every request."""
    ef = embedding_function or get_chroma_embedding_function()
    col = client.get_or_create_collection(name=name, embedding_function=ef, configuration=COSINE)
    log.info("event=collection.opened name=%s count=%d", name, col.count())
    return col


def create_collection(client: ClientAPI, name: str, embedding_function=None) -> Collection:
    """create_collection: fails if the name exists."""
    ef = embedding_function or get_chroma_embedding_function()
    col = client.create_collection(name=name, embedding_function=ef, configuration=COSINE)
    log.info("event=collection.created name=%s", name)
    return col


def list_collections(client: ClientAPI) -> list[dict]:
    rows = [{"name": c.name, "count": c.count()} for c in client.list_collections()]
    log.info("event=collection.listed total=%d", len(rows))
    return rows


def get_existing_collection(client: ClientAPI, name: str, embedding_function=None) -> Collection:
    """get_collection: the embedding function is not saved with the data, so pass it again (Chroma §1.4 tip)."""
    return client.get_collection(name=name, embedding_function=embedding_function or get_chroma_embedding_function())


def delete_collection(client: ClientAPI, name: str) -> None:
    client.delete_collection(name=name)
    log.info("event=collection.deleted name=%s", name)
