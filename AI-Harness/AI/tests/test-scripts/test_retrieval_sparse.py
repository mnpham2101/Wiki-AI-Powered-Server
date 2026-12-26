import pytest
from p5_corpus import assert_case, load_queries, p5_client, p5_ef, show  # noqa: F401
from ai_service.retrieval.scope import scope_collections
from ai_service.retrieval.sparse import sparse_search, tokenize

CASES = [q for q in load_queries() if q["strategy"] == "sparse"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_sparse_cases(case, p5_client, p5_ef):
    scoped = scope_collections(p5_client, case["user_id"], p5_ef)
    results = sparse_search(scoped, case["query"], case["k"], where=case.get("where"))
    show(case["id"], case["user_id"], "sparse", case["query"], results)
    assert_case(case, results)


def test_tokenize_keeps_codes_and_drops_punctuation():
    assert tokenize("Order QV-9032, firmware ZX-4471.") == ["order", "qv-9032", "firmware", "zx-4471"]


def test_rare_code_score_is_exact_bm25(p5_client, p5_ef):
    top = sparse_search(scope_collections(p5_client, "alice", p5_ef), "ZX-4471", 3)[0]
    assert top.score == pytest.approx(1.4720, abs=1e-4)     # rank_bm25 defaults, 8 docs in scope


def test_where_is_applied_before_bm25(p5_client, p5_ef):
    scoped = scope_collections(p5_client, "alice", p5_ef)
    tables = sparse_search(scoped, "nitrile gloves", 3, where={"content_type": "table"})
    assert [r.metadata["chunk_id"] for r in tables] == ["a11ce0000001:v1:2"]
    assert tables[0].score == pytest.approx(-0.5493, abs=1e-4)   # 1-doc corpus: negative IDF, still a hit
    assert sparse_search(scoped, "nitrile gloves", 3, where={"content_type": "text"}) == []


def test_empty_query_or_empty_scope_returns_nothing(p5_client, p5_ef):
    scoped = scope_collections(p5_client, "alice", p5_ef)
    assert sparse_search(scoped, "?!", 3) == []
    assert sparse_search(scoped, "ZX-4471", 3, where={"doc_id": "does-not-exist"}) == []
