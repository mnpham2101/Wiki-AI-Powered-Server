import pytest

from app.rag.fusion import rrf


def test_worked_example_from_the_breakdown():
    fused = rrf({"vector": ["A", "B", "C"], "bm25": ["C", "A", "D"]})
    assert [f[0] for f in fused] == ["A", "C", "B", "D"]
    scores = {cid: score for cid, score, _ in fused}
    assert scores["A"] == pytest.approx(1 / 61 + 1 / 62)
    assert scores["C"] == pytest.approx(1 / 63 + 1 / 61)
    assert scores["B"] == pytest.approx(1 / 62)
    assert scores["D"] == pytest.approx(1 / 63)
    sources = {cid: src for cid, _, src in fused}
    assert sources == {"A": ("vector", "bm25"), "C": ("vector", "bm25"),
                       "B": ("vector",), "D": ("bm25",)}


def test_single_ranking_passes_through():
    fused = rrf({"bm25": ["x", "y", "z"]})
    assert [f[0] for f in fused] == ["x", "y", "z"]
    assert all(f[2] == ("bm25",) for f in fused)


def test_tie_break_is_stable_on_chunk_id():
    fused = rrf({"vector": ["b", "a"], "bm25": ["a", "b"]})  # equal scores
    assert [f[0] for f in fused] == ["a", "b"]


def test_empty_and_duplicates():
    assert rrf({}) == []
    assert rrf({"vector": []}) == []
    fused = rrf({"vector": ["a", "a"]})
    assert len(fused) == 1 and fused[0][1] == pytest.approx(1 / 61)
