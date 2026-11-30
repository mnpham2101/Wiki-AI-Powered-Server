import pytest

from app.rag import Bm25Cache, Bm25Index
from app.rag.tokenizer import tokenize

from .conftest import make_chunk


def corpus():
    return [
        make_chunk("a", "The watchdog shall be supervised by the OS.", requirement_ids=["SRS_BSW_00001"]),
        make_chunk("b", "Startup of the ECU is described here. [SRS_BSW_00003] applies.",
                   requirement_ids=["SRS_BSW_00003"], doc_id="d2", process_id="SWE.1"),
        make_chunk("c", "See section 5.2.1 for the error handling."),
        make_chunk("t", "| Signal | Period |\n| --- | --- |\n| EngineSpeed | 10ms |", chunk_type="table",
                   heading_path=["Signals"], caption="Signal table"),
        make_chunk("g", "Sequence diagram", chunk_type="diagram", caption="Wakeup flow",
                   plantuml="@startuml\nBswM -> EcuM: RequestRun\n@enduml"),
    ]


def ids(hits):
    return [c.chunk_id for c, _ in hits]


def test_tokenizer_keeps_identifiers_whole():
    toks = tokenize("See [SRS_BSW_00003], SWS_Os_00012 and section 5.2.1. Done.")
    assert "srs_bsw_00003" in toks and "sws_os_00012" in toks
    assert "5.2.1" in toks and "done" in toks
    assert "srs" in toks and "bsw" in toks  # sub-parts for partial queries


def test_exact_requirement_id_ranks_its_chunk_first():
    assert ids(Bm25Index.build(corpus()).search("what does [SRS_BSW_00003] say", k=3))[0] == "b"


def test_dotted_number_is_found():
    assert ids(Bm25Index.build(corpus()).search("5.2.1", k=3)) == ["c"]


def test_bm25_finds_id_where_fake_dense_search_does_not(index, embedder):
    index.add("ws", corpus())
    dense = {h.chunk.chunk_id: h.score
             for h in index.search("ws", embedder.embed(["SRS_BSW_00003"])[0], k=5)}
    assert dense["b"] == dense["c"]  # the embedding cannot tell the ID's chunk from an unrelated one
    assert Bm25Cache(index).search("ws", "SRS_BSW_00003", 1)[0][0].chunk_id == "b"


def test_non_matching_documents_are_dropped():
    assert Bm25Index.build(corpus()).search("zzzunknown", k=5) == []
    assert ids(Bm25Index.build(corpus()).search("watchdog", k=5)) == ["a"]


def test_table_cells_and_diagram_caption_and_plantuml_are_searchable():
    idx = Bm25Index.build(corpus())
    assert ids(idx.search("EngineSpeed", 1)) == ["t"]
    assert ids(idx.search("Wakeup", 1)) == ["g"]
    assert ids(idx.search("EcuM", 1)) == ["g"]


def test_heading_path_and_requirement_ids_are_indexed():
    chunks = [make_chunk("x", "Body without the id.", heading_path=["Timing"], requirement_ids=["SRS_X_00009"]),
              make_chunk("y", "Other body.")]
    idx = Bm25Index.build(chunks)
    assert ids(idx.search("SRS_X_00009", 1)) == ["x"]
    assert ids(idx.search("timing", 1)) == ["x"]


def test_filters_restrict_results():
    idx = Bm25Index.build(corpus())
    assert set(ids(idx.search("srs_bsw_00003 watchdog", 5))) == {"a", "b"}
    assert ids(idx.search("srs_bsw_00003 watchdog", 5, {"doc_id": "d2"})) == ["b"]
    assert ids(idx.search("signal", 5, {"chunk_type": "table"})) == ["t"]
    assert ids(idx.search("srs_bsw", 5, {"process_id": "SWE.1"})) == ["b"]
    assert ids(idx.search("srs_bsw", 5, {"requirement_ids": ["SRS_BSW_00001"]})) == ["a"]
    with pytest.raises(ValueError):
        idx.search("x", 5, {"colour": "red"})


def test_ties_break_on_chunk_id():
    chunks = [make_chunk("b2", "same words"), make_chunk("b1", "same words")]
    assert ids(Bm25Index.build(chunks).search("same", 5)) == ["b1", "b2"]


def test_empty_index_and_empty_query():
    assert Bm25Index.build([]).search("anything", 3) == []
    assert Bm25Index.build(corpus()).search("   ", 3) == []


def test_cache_reused_then_rebuilt_when_chunks_change(index):
    index.add("ws", corpus())
    cache = Bm25Cache(index)
    cache.search("ws", "watchdog", 3)
    cache.search("ws", "watchdog", 3)
    assert cache.builds == 1
    index.add("ws", [make_chunk("n", "A brand new watchdog paragraph.", doc_id="d3")])
    assert ids(cache.search("ws", "brand", 3)) == ["n"]
    assert cache.builds == 2
    index.remove_document("ws", "d3")
    assert cache.search("ws", "brand", 3) == []
    assert cache.builds == 3


def test_cache_is_per_workspace_and_empty_workspace_is_empty(index):
    index.add("ws", corpus())
    index.add("other", [make_chunk("o", "secret watchdog", workspace_id="other")])
    cache = Bm25Cache(index)
    assert ids(cache.search("other", "watchdog", 5)) == ["o"]
    assert "o" not in ids(cache.search("ws", "watchdog", 5))
    assert cache.search("nobody", "watchdog", 5) == []
