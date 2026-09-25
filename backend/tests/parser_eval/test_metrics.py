from collections import Counter

from app.chunking import Chunk
from app.parser_eval.metrics import EvalConfig, chunk_words, judge, table_integrity, text_recall
from app.parser_eval.oracle import Expected


def _chunk(text, kind="text"):
    return Chunk(chunk_type=kind, text=text, heading_path=["Doc"])


def test_text_recall_counts_repeats_and_names_missing_words():
    expected = Expected(words=Counter("shall shall react within ten ms".split()))
    score = text_recall(expected, [_chunk("The controller shall react within ten")])
    assert (score.expected, score.found) == (6, 4)
    assert score.missing_sample == ["ms", "shall"]


def test_extra_chunk_words_are_not_penalised():
    expected = Expected(words=Counter(["alpha"]))
    assert text_recall(expected, [_chunk("alpha beta gamma")]).recall == 1.0


TABLE = "| Signal | Limit |\n| --- | --- |\n| BrakeReq | 10 ms |"


def test_table_integrity_passes_when_every_cell_is_in_a_table_chunk():
    expected = Expected(tables=[[["Signal", "Limit"], ["BrakeReq", "10 ms"]]])
    score = table_integrity(expected, [_chunk(TABLE, "table")])
    assert score.cell_recall == 1.0 and score.tables_out_of_order == 0
    assert judge(text_recall(Expected(), []), score).passed


def test_table_flattened_into_prose_fails_even_if_words_survive():
    expected = Expected(tables=[[["Signal", "Limit"], ["BrakeReq", "10 ms"]]])
    score = table_integrity(expected, [_chunk("Signal Limit BrakeReq 10 ms")])
    verdict = judge(text_recall(Expected(), []), score)
    assert not verdict.passed and any("no table chunk" in r for r in verdict.reasons)
    assert score.cells_found == 0


def test_dropped_cell_is_reported_and_fails():
    expected = Expected(tables=[[["Signal", "Limit"], ["BrakeReq", "10 ms"]]])
    score = table_integrity(expected, [_chunk("| Signal | Limit |\n| BrakeReq |", "table")])
    assert score.missing_cells_sample == ["10 ms"]
    assert not judge(text_recall(Expected(), []), score).passed


def test_rows_out_of_order_fail():
    expected = Expected(tables=[[["a1"], ["b2"]]])
    score = table_integrity(expected, [_chunk("| b2 |\n| a1 |", "table")])
    assert score.tables_out_of_order == 1


def test_lower_threshold_lets_a_real_document_pass():
    expected = Expected(words=Counter(["a"] * 99 + ["b"]))
    score = text_recall(expected, [_chunk("a " * 99)])
    tables = table_integrity(Expected(), [])
    assert not judge(score, tables).passed
    assert judge(score, tables, EvalConfig(min_text_recall=0.98)).passed


def test_headings_in_the_path_count_once_however_many_chunks_repeat_them():
    chunks = [Chunk(chunk_type="text", text="body", heading_path=["Doc", "Scope"]) for _ in range(3)]
    got = chunk_words(chunks)
    assert got["scope"] == 1 and got["doc"] == 1 and got["body"] == 3


def test_diagram_plantuml_words_count_as_carried():
    chunk = Chunk(chunk_type="diagram", text="Figure 1", heading_path=["Doc"], plantuml="participant Daemon")
    assert chunk_words([chunk])["daemon"] == 1
