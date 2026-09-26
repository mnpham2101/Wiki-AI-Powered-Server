import pytest

from app.rag import RetrievedChunk
from app.rag.rerank import CrossEncoderReranker, LexicalReranker, NoopReranker

from .conftest import make_chunk


def cands():
    return [
        RetrievedChunk(make_chunk("a", "The watchdog is supervised by the OS."), 0.03, ("vector",)),
        RetrievedChunk(make_chunk("b", "Requirement [SRS_BSW_00003] defines startup."), 0.02, ("vector", "bm25")),
        RetrievedChunk(make_chunk("c", "Unrelated paragraph about the bus."), 0.01, ("bm25",)),
    ]


def test_noop_keeps_order_and_truncates():
    out = NoopReranker().rerank("anything", cands(), 2)
    assert [r.chunk.chunk_id for r in out] == ["a", "b"]
    assert out[0].score == 0.03


def test_lexical_promotes_exact_id():
    out = LexicalReranker().rerank("what does SRS_BSW_00003 define?", cands(), 3)
    assert out[0].chunk.chunk_id == "b"
    assert out[0].sources == ("vector", "bm25")  # provenance survives
    assert out[0].score > out[1].score


def test_lexical_prefers_phrase_and_is_deterministic():
    chunks = [
        RetrievedChunk(make_chunk("p", "supervised the watchdog"), 0.02, ("vector",)),
        RetrievedChunk(make_chunk("q", "the watchdog is supervised"), 0.01, ("vector",)),
    ]
    first = LexicalReranker().rerank("watchdog is supervised", chunks, 2)
    assert first[0].chunk.chunk_id == "q"
    assert first == LexicalReranker().rerank("watchdog is supervised", chunks, 2)


def test_lexical_ties_keep_input_order_and_top_k():
    out = LexicalReranker().rerank("zzz", cands(), 2)
    assert [r.chunk.chunk_id for r in out] == ["a", "b"]


def test_lexical_reads_heading_path():
    chunks = [RetrievedChunk(make_chunk("k", "body"), 0.0, ()),
              RetrievedChunk(make_chunk("h", "body", heading_path=["Timing"]), 0.0, ())]
    assert LexicalReranker().rerank("timing", chunks, 1)[0].chunk.chunk_id == "h"


class FakeModel:
    def predict(self, pairs):
        return [float("SRS_BSW_00003" in text) for _, text in pairs]


def test_cross_encoder_with_injected_model():
    out = CrossEncoderReranker(model=FakeModel()).rerank("q", cands(), 2)
    assert out[0].chunk.chunk_id == "b" and out[0].score == 1.0
    assert CrossEncoderReranker(model=FakeModel()).rerank("q", [], 2) == []


def test_cross_encoder_import_is_lazy_and_clear():
    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        with pytest.raises(ImportError, match="sentence-transformers"):
            CrossEncoderReranker()
    else:
        pytest.skip("sentence-transformers installed; would download a model")
