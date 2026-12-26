import logging

from chromadb.errors import InvalidArgumentError

from ai_service.retrieval.dense import dense_search
from ai_service.retrieval.models import STRATEGIES, RetrievedChunk
from ai_service.retrieval.scope import scope_collections
from ai_service.retrieval.sparse import sparse_search

log = logging.getLogger("ai.retrieval")
MAX_K = 20
SEARCH = {"dense": dense_search, "sparse": sparse_search}


def retrieve(user_id: str, query: str, strategy: str = "dense", k: int = 4, *,
             where: dict | None = None, client=None, embedding_function=None) -> list[RetrievedChunk]:
    """Top-k chunks for user_id from user_<user_id> + core_kb only. Raises ValueError on bad input."""
    if strategy not in STRATEGIES:
        raise ValueError(f"strategy must be one of {STRATEGIES}, got {strategy!r}")
    if not 1 <= k <= MAX_K:
        raise ValueError(f"k must be between 1 and {MAX_K}")
    if not query or not query.strip():
        raise ValueError("query must not be empty")
    if client is None:
        from ai_service.vectorstore.client import connect
        client = connect()
    if embedding_function is None:
        from ai_service.llm.client import get_chroma_embedding_function
        embedding_function = get_chroma_embedding_function()

    scoped = scope_collections(client, user_id, embedding_function)   # validates user_id
    try:
        results = SEARCH[strategy](scoped, query, k, where)
    except InvalidArgumentError as e:                # e.g. where={"$bogus": 1}
        raise ValueError(f"invalid where filter: {e}") from e

    user_hits = sum(r.metadata["owner_type"] == "user" for r in results)
    log.info(
        "event=retrieve.done strategy=%s user=%s k=%d results=%d user_hits=%d core_hits=%d top=%s top_score=%s",
        strategy, user_id, k, len(results), user_hits, len(results) - user_hits,
        results[0].metadata["chunk_id"] if results else "-",
        f"{results[0].score:.3f}" if results else "-",
    )
    return results
