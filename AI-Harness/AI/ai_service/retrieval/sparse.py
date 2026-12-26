import re

from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document

from ai_service.retrieval.models import RetrievedChunk, sort_top_k
from ai_service.retrieval.scope import ScopedCollection, tag

TOKEN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")     # keeps codes like zx-4471 whole


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def load_documents(scoped: list[ScopedCollection], where: dict | None = None) -> list[Document]:
    """Read every in-scope chunk (optionally filtered) as LangChain Documents."""
    docs: list[Document] = []
    for sc in scoped:
        got = sc.collection.get(where=where or None, include=["documents", "metadatas"])
        for cid, text, meta in zip(got["ids"], got["documents"], got["metadatas"]):
            docs.append(Document(page_content=text, metadata=tag(meta, sc, cid)))
    return docs


def sparse_search(scoped: list[ScopedCollection], query: str, k: int,
                  where: dict | None = None) -> list[RetrievedChunk]:
    docs = load_documents(scoped, where)
    tokens = tokenize(query)
    if not docs or not tokens:
        return []                                   # BM25Okapi cannot be built on an empty corpus
    # ONE index over user + core, so IDF (and therefore scores) are comparable across both.
    retriever = BM25Retriever.from_documents(docs, k=k, preprocess_func=tokenize)
    top_docs = retriever.invoke(query)              # top-k Documents, no scores
    raw = retriever.vectorizer.get_scores(tokens)   # BM25Okapi score per document, same order
    score_of = {d.metadata["chunk_id"]: float(s) for d, s in zip(retriever.docs, raw)}
    wanted = set(tokens)
    hits = [RetrievedChunk(d.page_content, d.metadata, round(score_of[d.metadata["chunk_id"]], 4))
            for d in top_docs
            if wanted & set(tokenize(d.page_content))]    # no shared word -> not a hit
    return sort_top_k(hits, k)
