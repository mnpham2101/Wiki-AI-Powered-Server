import logging
import re

from chromadb.api import ClientAPI
from langchain_core.documents import Document

from ai_service.vectorstore import chroma_ops

log = logging.getLogger("ai.vectorstore")

# Chroma names must start and end with a letter or digit, so the id must end with one too.
USER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$")
CORE_KB_COLLECTION = "core_kb"
SCALAR = (str, int, float, bool)


def user_collection_name(user_id: str) -> str:
    if not USER_ID_RE.match(user_id or ""):
        raise ValueError(f"invalid user_id {user_id!r}")
    return f"user_{user_id}"


def chunk_id(doc_id: str, version: int, chunk_index: int) -> str:
    return f"{doc_id}:v{version}:{chunk_index}"


class UserDocumentStore:
    owner_type = "user"

    def __init__(self, client: ClientAPI, user_id: str, embedding_function=None):
        self.client = client
        self.owner_id = user_id
        self.name = user_collection_name(user_id)
        self.collection = chroma_ops.open_collection(client, self.name, embedding_function)

    def info(self) -> dict:
        return {"name": self.name, "count": self.collection.count()}

    def _metadata(self, chunk: Document, doc_id: str, version: int, index: int) -> dict:
        meta = {k: v for k, v in chunk.metadata.items() if isinstance(v, SCALAR)}
        meta.update(chunk_index=index, doc_id=doc_id, version=version,
                    owner_type=self.owner_type, owner_id=self.owner_id)
        return meta

    def add_chunks(self, doc_id: str, version: int, chunks: list[Document]) -> list[str]:
        if not chunks:
            return []
        ids = [chunk_id(doc_id, version, i) for i in range(len(chunks))]
        self.collection.add(
            ids=ids,
            documents=[c.page_content for c in chunks],
            metadatas=[self._metadata(c, doc_id, version, i) for i, c in enumerate(chunks)],
        )
        log.info("event=embedding.added collection=%s doc_id=%s version=%d chunks=%d",
                 self.name, doc_id, version, len(ids))
        for item_id, c in zip(ids, chunks):
            log.info('event=embedding.chunk id=%s chars=%d preview="%s"',
                     item_id, len(c.page_content), " ".join(c.page_content.split())[:80])
        return ids

    def get_document(self, doc_id: str) -> dict:
        res = self.collection.get(where={"doc_id": doc_id}, include=["documents", "metadatas"])
        rows = sorted(zip(res["ids"], res["documents"], res["metadatas"]), key=lambda r: r[2]["chunk_index"])
        return {"ids": [r[0] for r in rows], "documents": [r[1] for r in rows], "metadatas": [r[2] for r in rows]}

    def list_documents(self) -> list[dict]:
        res = self.collection.get(include=["metadatas"])
        docs: dict[str, dict] = {}
        for m in res["metadatas"]:
            d = docs.setdefault(m["doc_id"], {"doc_id": m["doc_id"], "source": m.get("source", ""), "versions": set(), "chunks": 0})
            d["versions"].add(m["version"])
            d["chunks"] += 1
        return [{**d, "versions": sorted(d["versions"])} for d in sorted(docs.values(), key=lambda d: d["doc_id"])]

    def update_chunk(self, item_id: str, *, text: str | None = None, metadata: dict | None = None) -> None:
        current = self.collection.get(ids=[item_id], include=["metadatas"])
        if not current["ids"]:
            raise KeyError(item_id)
        meta = None
        if metadata:
            meta = {**current["metadatas"][0], **metadata,
                    "owner_type": self.owner_type, "owner_id": self.owner_id}
        chroma_ops.update_items(self.collection, [item_id],
                                documents=[text] if text is not None else None,
                                metadatas=[meta] if meta else None)

    def delete_document(self, doc_id: str) -> int:
        n = len(self.collection.get(where={"doc_id": doc_id}, include=["metadatas"])["ids"])
        if n:
            self.collection.delete(where={"doc_id": doc_id})
        log.info("event=embedding.deleted collection=%s doc_id=%s removed=%d", self.name, doc_id, n)
        return n

    def replace_document(self, doc_id: str, version: int, chunks: list[Document]) -> dict:
        removed = self.delete_document(doc_id)
        ids = self.add_chunks(doc_id, version, chunks)
        return {"removed": removed, "added": len(ids), "ids": ids}

    def query(self, text: str, n_results: int = 4, where: dict | None = None) -> list[dict]:
        hits = chroma_ops.query(self.collection, text, n_results=n_results, where=where)
        for h in hits:
            h["collection"] = self.name
        return hits

    def drop(self) -> None:
        chroma_ops.delete_collection(self.client, self.name)


class CoreKBStore(UserDocumentStore):
    """The one shared collection. Same API; owner_type='core', owner_id=''."""
    owner_type = "core"

    def __init__(self, client: ClientAPI, embedding_function=None):
        self.client = client
        self.owner_id = ""
        self.name = CORE_KB_COLLECTION
        self.collection = chroma_ops.open_collection(client, self.name, embedding_function)


def readable_stores(client: ClientAPI, user_id: str, embedding_function=None) -> list[UserDocumentStore]:
    """Knowledge Isolation Principle: a user reads their own collection plus core_kb, nothing else."""
    return [UserDocumentStore(client, user_id, embedding_function), CoreKBStore(client, embedding_function)]
