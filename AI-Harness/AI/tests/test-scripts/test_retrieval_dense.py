import chromadb
import numpy as np
import pytest
from p5_corpus import assert_case, load_queries, p5_client, p5_ef, show  # noqa: F401
from ai_service.retrieval.dense import dense_search
from ai_service.retrieval.scope import scope_collections

CASES = [q for q in load_queries() if q["strategy"] == "dense" and not q.get("live_only")]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_dense_cases(case, p5_client, p5_ef):
    scoped = scope_collections(p5_client, case["user_id"], p5_ef)
    results = dense_search(scoped, case["query"], case["k"], where=case.get("where"))
    show(case["id"], case["user_id"], "dense", case["query"], results)
    assert_case(case, results)


def test_dense_score_is_cosine_similarity(p5_client, p5_ef):
    query = "how many minutes does the lamp warm up"
    top = dense_search(scope_collections(p5_client, "alice", p5_ef), query, 1)[0]
    q, d = (np.array(v) for v in p5_ef([query, top.content]))
    cosine = float(q @ d / (np.linalg.norm(q) * np.linalg.norm(d)))   # = 1 - scipy distance.cosine
    assert top.score == pytest.approx(cosine, abs=1e-3)


def test_dense_always_returns_neighbours_but_never_other_users(p5_client, p5_ef):
    results = dense_search(scope_collections(p5_client, "alice", p5_ef), "QV-9032", 3)
    show("D-iso", "alice", "dense", "QV-9032", results)
    assert len(results) == 3                                   # dense returns k neighbours
    assert all(r.metadata["owner_id"] in ("alice", "") for r in results)


def test_empty_collection_is_skipped(tmp_path, p5_ef):
    client = chromadb.PersistentClient(path=str(tmp_path))
    client.get_or_create_collection("user_dave", embedding_function=p5_ef,
                                    configuration={"hnsw": {"space": "cosine"}})
    assert dense_search(scope_collections(client, "dave", p5_ef), "anything", 3) == []
