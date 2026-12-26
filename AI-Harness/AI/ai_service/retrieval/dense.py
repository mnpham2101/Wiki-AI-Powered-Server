from ai_service.retrieval.models import RetrievedChunk, sort_top_k
from ai_service.retrieval.scope import ScopedCollection, tag


def dense_search(scoped: list[ScopedCollection], query: str, k: int,
                 where: dict | None = None) -> list[RetrievedChunk]:
    hits: list[RetrievedChunk] = []
    for sc in scoped:
        size = sc.collection.count()
        if size == 0:
            continue                                  # n_results must be >= 1
        res = sc.collection.query(
            query_texts=[query],                      # a list, even for one query
            n_results=min(k, size),
            where=where or None,                      # {} is not a valid filter
            include=["documents", "metadatas", "distances"],
        )
        for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0],
                                        res["metadatas"][0], res["distances"][0]):
            hits.append(RetrievedChunk(doc, tag(meta, sc, cid), round(1.0 - float(dist), 4)))
    return sort_top_k(hits, k)
