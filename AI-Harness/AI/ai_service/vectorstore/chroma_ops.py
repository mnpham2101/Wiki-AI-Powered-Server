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


def _rows(res: dict) -> list[dict]:
    """get() returns flat lists (Chroma §1.5); turn them into one dict per item."""
    n = len(res["ids"])
    docs = res.get("documents") or [None] * n
    metas = res.get("metadatas") or [None] * n
    return [{"id": i, "document": d, "metadata": m} for i, d, m in zip(res["ids"], docs, metas)]


def inspect(collection: Collection, n: int = 2) -> dict:
    summary = {"name": collection.name, "count": collection.count(), "peek_ids": collection.peek(n)["ids"]}
    log.info("event=collection.inspected name=%s count=%d", summary["name"], summary["count"])
    return summary


def get_items(collection: Collection, ids: list[str] | None = None, where: dict | None = None) -> list[dict]:
    res = collection.get(ids=ids, where=where, include=["documents", "metadatas"])
    log.info("event=items.got collection=%s matched=%d", collection.name, len(res["ids"]))
    return _rows(res)


def get_embedding(collection: Collection, item_id: str) -> list[float]:
    return list(collection.get(ids=[item_id], include=["embeddings"])["embeddings"][0])


def add_items(collection: Collection, items: list[dict], *, id_key: str = "id", text_key: str = "text",
              embeddings: list[list[float]] | None = None) -> int:
    """Parallel lists ids/documents/metadatas; everything except id and text becomes metadata."""
    collection.add(
        ids=[it[id_key] for it in items],
        documents=[it[text_key] for it in items],
        metadatas=[{k: v for k, v in it.items() if k not in (id_key, text_key)} or None for it in items],
        embeddings=embeddings,
    )
    log.info("event=items.added collection=%s count=%d", collection.name, len(items))
    return len(items)


def update_items(collection: Collection, ids: list[str], *, documents: list[str] | None = None,
                 metadatas: list[dict] | None = None) -> None:
    """update(): ids must exist. Chroma ignores missing ids silently, so callers check first."""
    collection.update(ids=ids, documents=documents, metadatas=metadatas)
    log.info("event=items.updated collection=%s ids=%s text_changed=%s", collection.name, ",".join(ids), documents is not None)


def upsert_items(collection: Collection, items: list[dict], *, id_key: str = "id", text_key: str = "text") -> int:
    collection.upsert(
        ids=[it[id_key] for it in items],
        documents=[it[text_key] for it in items],
        metadatas=[{k: v for k, v in it.items() if k not in (id_key, text_key)} or None for it in items],
    )
    log.info("event=items.upserted collection=%s count=%d", collection.name, len(items))
    return len(items)


def delete_items(collection: Collection, *, ids: list[str] | None = None, where: dict | None = None) -> int:
    if ids is None and where is None:
        raise ValueError("delete_items needs ids or where")      # Chroma refuses an unfiltered delete
    before = collection.count()
    collection.delete(ids=ids, where=where)
    removed = before - collection.count()
    log.info("event=items.deleted collection=%s removed=%d", collection.name, removed)
    return removed


def query(collection: Collection, text: str, n_results: int = 3, *,
          where: dict | None = None, where_document: dict | None = None) -> list[dict]:
    res = collection.query(
        query_texts=[text],                       # a list, even for one query
        n_results=n_results,
        where=where,
        where_document=where_document,
        include=["documents", "metadatas", "distances"],
    )
    ids = (res["ids"] or [[]])[0]
    docs = (res.get("documents") or [[]])[0] or [None] * len(ids)
    metas = (res.get("metadatas") or [[]])[0] or [None] * len(ids)
    dists = (res.get("distances") or [[]])[0] or [None] * len(ids)
    hits = [
        {"id": i, "document": d, "metadata": m, "distance": dist}
        for i, d, m, dist in zip(ids, docs, metas, dists)
    ]                                             # [0] = results of the first (only) query
    log.info("event=collection.queried collection=%s hits=%d top=%s", collection.name, len(hits), hits[0]["id"] if hits else "-")
    return hits


def where_all(**equals) -> dict:
    """{"a": 1} for one condition, {"$and": [{"a": 1}, {"b": 2}]} for several (Chroma §1.9)."""
    clauses = [{k: v} for k, v in equals.items()]
    if not clauses:
        raise ValueError("where_all needs at least one condition")
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}
