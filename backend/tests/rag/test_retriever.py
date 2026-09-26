import pytest

from app.rag import RetrievalConfig, build_retriever

from .conftest import make_chunk


def seed(index):
    index.add("ws", [
        make_chunk("wd", "Watchdog monitoring is performed cyclically.", doc_id="d1"),
        make_chunk("id", "Startup is defined by [SRS_BSW_00003].", doc_id="d2",
                   requirement_ids=["SRS_BSW_00003"], process_id="SWE.1"),
        make_chunk("both", "The watchdog supervision satisfies SRS_BSW_00003 requirement.", doc_id="d2"),
        make_chunk("tbl", "| Signal | Period |\n| --- | --- |\n| EngineSpeed | 10ms |", chunk_type="table",
                   doc_id="d3", heading_path=["Signals"]),
        make_chunk("dg", "Sequence diagram", chunk_type="diagram", doc_id="d3", caption="Wakeup flow",
                   plantuml="@startuml\nBswM -> EcuM: RequestRun\n@enduml"),
        make_chunk("noise", "Communication over the bus uses messages.", doc_id="d4"),
    ])
    return build_retriever(index, index.embedder)


def ids(results):
    return [r.chunk.chunk_id for r in results]


def test_paraphrase_is_found_by_vector_only(index):
    r = seed(index)
    hits = r.retrieve("ws", "supervise", k=3)  # "monitoring" shares no word with the query
    wd = next(h for h in hits if h.chunk.chunk_id == "wd")
    assert wd.sources == ("vector",)


def test_id_query_is_found_by_bm25_and_ranked_first(index):
    r = seed(index)
    hits = r.retrieve("ws", "SRS_BSW_00003", k=3)
    assert hits[0].chunk.chunk_id in {"id", "both"}
    assert "bm25" in hits[0].sources
    assert "bm25" in next(h for h in hits if h.chunk.chunk_id == "id").sources
    # the dense side alone cannot single the ID's chunk out
    dense = r.retrieve_vector("ws", "SRS_BSW_00003", k=1)
    assert dense[0].chunk.chunk_id not in {"id"}


def test_chunk_found_by_both_lists_both_sources(index):
    r = seed(index)
    hits = r.retrieve("ws", "watchdog supervision SRS_BSW_00003", k=5)
    both = next(h for h in hits if h.chunk.chunk_id == "both")
    assert set(both.sources) == {"vector", "bm25"}
    assert ids(hits).count("both") == 1  # deduplicated


def test_k_is_honoured_and_results_are_ordered(index):
    r = seed(index)
    hits = r.retrieve("ws", "watchdog", k=2)
    assert len(hits) == 2
    assert hits[0].score >= hits[1].score
    assert len(r.retrieve("ws", "watchdog", k=50)) <= 6
    assert len(r.retrieve("ws", "watchdog")) <= 5  # default_k


def test_filters_apply_to_both_retrievers(index):
    r = seed(index)
    trace = r.retrieve_with_trace("ws", "watchdog SRS_BSW_00003", k=5, filters={"doc_id": "d2"})
    for stage in (trace.vector, trace.bm25, trace.fused, trace.results):
        assert {h.chunk.doc_id for h in stage} <= {"d2"}
    assert trace.vector and trace.bm25
    tables = r.retrieve("ws", "EngineSpeed", k=5, filters={"chunk_type": "table"})
    assert ids(tables) == ["tbl"]
    assert index.search_calls[-1]["filters"] == {"chunk_type": "table"}  # passed to the store too
    assert ids(r.retrieve("ws", "SRS_BSW_00003", k=5, filters={"process_id": "SWE.1"})) == ["id"]
    assert r.retrieve("ws", "EngineSpeed", k=5, filters={"doc_id": "nope"}) == []


def test_table_and_diagram_are_retrievable_by_cell_and_caption(index):
    r = seed(index)
    assert ids(r.retrieve("ws", "EngineSpeed 10ms", k=1)) == ["tbl"]
    assert ids(r.retrieve("ws", "Wakeup", k=1)) == ["dg"]
    assert ids(r.retrieve("ws", "EcuM RequestRun", k=1)) == ["dg"]


def test_workspaces_are_isolated(index):
    r = seed(index)
    index.add("other", [make_chunk("secret", "Confidential watchdog SRS_BSW_00003 data.", workspace_id="other")])
    assert "secret" not in ids(r.retrieve("ws", "watchdog SRS_BSW_00003", k=10))
    assert ids(r.retrieve("other", "watchdog SRS_BSW_00003", k=10)) == ["secret"]


def test_empty_workspace_returns_empty_list(index, embedder):
    r = build_retriever(index, embedder)
    assert r.retrieve("nobody", "watchdog") == []
    assert r.retrieve_vector("nobody", "watchdog") == [] and r.retrieve_bm25("nobody", "watchdog") == []


def test_invalid_arguments_raise(index):
    r = seed(index)
    with pytest.raises(ValueError):
        r.retrieve("ws", "   ")
    with pytest.raises(ValueError):
        r.retrieve("ws", "watchdog", k=0)
    with pytest.raises(ValueError):
        r.retrieve("ws", "watchdog", filters={"colour": "red"})


def test_cache_invalidates_after_reingest(index):
    r = seed(index)
    assert r.retrieve_bm25("ws", "Brandnewterm") == []
    index.add("ws", [make_chunk("fresh", "The Brandnewterm appears.", doc_id="d9")])
    assert ids(r.retrieve("ws", "Brandnewterm", k=1)) == ["fresh"]
    index.remove_document("ws", "d9")
    assert r.retrieve_bm25("ws", "Brandnewterm") == []


def test_each_stage_is_callable_on_its_own(index):
    r = seed(index)
    assert {h.sources for h in r.retrieve_vector("ws", "watchdog", k=3)} == {("vector",)}
    assert {h.sources for h in r.retrieve_bm25("ws", "watchdog", k=3)} == {("bm25",)}
    trace = r.retrieve_with_trace("ws", "watchdog", k=2)
    assert trace.fused and len(trace.results) == 2


def test_reranker_options(index):
    r = seed(index)
    noop = build_retriever(index, index.embedder, reranker="none")
    fused = noop.retrieve_with_trace("ws", "watchdog SRS_BSW_00003", k=3)
    assert ids(fused.results) == ids(fused.fused)[:3]

    class Reverse:
        def rerank(self, query, candidates, top_k):
            return list(reversed(candidates))[:top_k]

    custom = build_retriever(index, index.embedder, reranker=Reverse(), config=RetrievalConfig(rerank_top_n=2))
    trace = custom.retrieve_with_trace("ws", "watchdog SRS_BSW_00003", k=1)
    assert ids(trace.results) == [ids(trace.fused)[1]]  # reranker saw only the top-2
    with pytest.raises(ValueError):
        build_retriever(index, index.embedder, reranker="magic")


def test_cross_encoder_option_falls_back_when_unavailable(index, caplog):
    try:
        import sentence_transformers  # noqa: F401
        pytest.skip("sentence-transformers installed; would download a model")
    except ImportError:
        pass
    with caplog.at_level("WARNING"):
        r = build_retriever(index, index.embedder, reranker="cross-encoder")
    assert "lexical" in caplog.text
    seed_r = seed(index)
    assert ids(r.retrieve("ws", "EngineSpeed", k=1)) == ids(seed_r.retrieve("ws", "EngineSpeed", k=1))
