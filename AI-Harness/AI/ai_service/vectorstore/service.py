import logging
import tempfile
from pathlib import Path

from chromadb.api import ClientAPI
from langchain_core.documents import Document

from ai_service.backend_client import BackendClient
from ai_service.vectorstore import chroma_ops
from ai_service.vectorstore.store import CoreKBStore, UserDocumentStore

log = logging.getLogger("ai.vectorstore")
DEFAULT_STRATEGY = "recursive_section"
STRATEGY_BY_FILE_TYPE = {"md": "recursive_section", "html": "recursive_section", "web": "recursive_section",
                         "pdf": "recursive_paragraph", "svg": "recursive_paragraph"}


def strategy_for(documents: list[Document]) -> str:
    file_type = documents[0].metadata.get("file_type", "") if documents else ""
    return STRATEGY_BY_FILE_TYPE.get(file_type, DEFAULT_STRATEGY)


class EmptyDocumentError(ValueError):
    pass


def default_parse(path: Path) -> list[Document]:
    from ai_service.parsers import parse
    return parse(str(path))


def default_chunk(documents: list[Document], strategy: str, **params) -> list[Document]:
    from ai_service.chunking.dispatcher import chunk
    return chunk(documents, strategy, **params)
    # P3 restarts chunk_index per input Document (each PDF page); the store's add_chunks()
    # renumbers 0..n-1 across the whole document, so chunk ids stay unique.


class EmbeddingService:
    def __init__(self, client: ClientAPI, embedding_function=None, backend: BackendClient | None = None,
                 parse_fn=default_parse, chunk_fn=default_chunk, strategy: str | None = None):
        self.client = client
        self.ef = embedding_function
        self.backend = backend or BackendClient()
        self.parse_fn, self.chunk_fn, self.strategy = parse_fn, chunk_fn, strategy

    def store_for(self, owner_type: str, owner_id: str) -> UserDocumentStore:
        if owner_type == "user":
            return UserDocumentStore(self.client, owner_id, self.ef)
        if owner_type == "core":
            return CoreKBStore(self.client, self.ef)
        raise ValueError(f"unknown owner_type {owner_type!r}")

    def embed_document(self, owner_type: str, owner_id: str, doc_id: str, version: int, filename: str,
                       source_user_id: str | None = None, chunk_size: int | None = None,
                       chunk_overlap: int | None = None) -> dict:
        # 0. select the store for the owner (user or core)
        store = self.store_for(owner_type, owner_id)
        log.info("event=embedding.started collection=%s doc_id=%s version=%d filename=%s",
                 store.name, doc_id, version, filename)
        # 1. fetch the bytes from the backend
        data = self.backend.get_file_content(doc_id, source_user_id or owner_id)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / Path(filename).name
            path.write_bytes(data)
            # 2. parse them into Document objects
            documents = self.parse_fn(path)
            # 3. chunk them with the strategy for the file type
            strategy = self.strategy or strategy_for(documents)
            params = {k: v for k, v in (("chunk_size", chunk_size), ("chunk_overlap", chunk_overlap))
                      if v is not None}
            chunks = self.chunk_fn(documents, strategy, **params)
        log.info("event=embedding.chunked doc_id=%s strategy=%s chunks=%d chunk_size=%s chunk_overlap=%s",
                 doc_id, strategy, len(chunks), params.get("chunk_size", "default"),
                 params.get("chunk_overlap", "default"))
        if not chunks:
            raise EmptyDocumentError(f"{filename}: no text to embed")
        # 4. replace the document in the store (nothing is deleted before this)
        result = store.replace_document(doc_id, version, chunks)
        # 5. verify by reading it back
        self.verify(store, doc_id)
        return {"collection": store.name, "doc_id": doc_id, "version": version, "chunk_count": result["added"]}

    def verify(self, store: UserDocumentStore, doc_id: str) -> dict:
        got = store.get_document(doc_id)
        versions = sorted({m["version"] for m in got["metadatas"]})
        log.info("event=embedding.verified collection=%s doc_id=%s count=%d versions=%s ids=%s",
                 store.name, doc_id, len(got["ids"]), versions, ",".join(got["ids"]))
        return {"count": len(got["ids"]), "versions": versions, "ids": got["ids"]}

    def delete_document(self, owner_type: str, owner_id: str, doc_id: str) -> int:
        return self.store_for(owner_type, owner_id).delete_document(doc_id)

    def list_collections(self) -> list[dict]:
        return chroma_ops.list_collections(self.client)

    def collection_items(self, name: str, doc_id: str | None = None) -> dict | None:
        if name not in [c.name for c in self.client.list_collections()]:
            return None
        col = chroma_ops.get_existing_collection(self.client, name, self.ef)
        res = col.get(where={"doc_id": doc_id} if doc_id else None, include=["documents", "metadatas"])
        return {"ids": res["ids"], "documents": res["documents"], "metadatas": res["metadatas"]}
