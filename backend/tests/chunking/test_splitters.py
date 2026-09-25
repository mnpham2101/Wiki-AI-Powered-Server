from app.chunking import Block, ChunkConfig, TextUnit, chunk_diagram, chunk_table, chunk_text_units


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def count_words(text: str) -> int:
    return len(text.split())


CFG = ChunkConfig(target_tokens=50, max_tokens=80, min_tokens=10, overlap_ratio=0.2,
                  max_table_tokens=40, max_diagram_tokens=30)


def test_small_units_are_packed_into_one_piece():
    pieces = chunk_text_units([TextUnit(words(10, "a")), TextUnit(words(10, "b"))], CFG, count_words)
    assert len(pieces) == 1
    assert pieces[0].overlap_chars == 0
    assert pieces[0].text == words(10, "a") + "\n\n" + words(10, "b")


def test_pieces_close_at_unit_boundaries_when_target_is_reached():
    units = [TextUnit(words(30, c)) for c in "abc"]
    pieces = chunk_text_units(units, CFG, count_words)
    assert len(pieces) == 3
    assert all(count_words(p.text) <= CFG.max_tokens for p in pieces)


def test_overlap_repeats_the_tail_of_previous_piece():
    units = [TextUnit(words(30, "a")), TextUnit(words(30, "b")), TextUnit(words(5, "c"))]
    pieces = chunk_text_units(units, CFG, count_words)
    assert pieces[0].overlap_chars == 0
    second = pieces[1]
    assert second.overlap_chars > 0
    overlap = second.text[:second.overlap_chars - 2]
    assert pieces[0].text.endswith(overlap)
    assert 0 < count_words(overlap) <= CFG.overlap_tokens


def test_small_last_unit_is_quoted_whole_as_overlap():
    units = [TextUnit(words(45, "a")), TextUnit("short tail sentence."), TextUnit(words(40, "b"))]
    pieces = chunk_text_units(units, CFG, count_words)
    assert pieces[1].text.startswith("short tail sentence.\n\n")


def test_requirement_is_never_quoted_partially_as_overlap():
    req = "[CP_RS_X_1] Title ⌈\n" + words(40, "r") + "\n⌋"
    pieces = chunk_text_units([TextUnit(req, "CP_RS_X_1"), TextUnit(words(40, "b"))], CFG, count_words)
    assert len(pieces) == 2
    assert pieces[1].overlap_chars == 0
    assert pieces[0].text == req


def test_oversized_unit_is_cut_at_sentence_boundaries():
    sentences = [f"Sentence {i} " + words(20, f"s{i}_") + "." for i in range(6)]
    pieces = chunk_text_units([TextUnit(" ".join(sentences))], CFG, count_words)
    assert len(pieces) > 1
    assert all(count_words(p.text) <= CFG.max_tokens + CFG.overlap_tokens for p in pieces)
    assert all(p.text.rstrip().endswith(".") for p in pieces)


def test_unbroken_run_is_hard_split():
    pieces = chunk_text_units([TextUnit("x" * 4000)], CFG)
    assert len(pieces) > 1
    assert "".join(p.text[p.overlap_chars:].replace("\n\n", "") for p in pieces).count("x") >= 4000


def test_no_units_gives_no_pieces():
    assert chunk_text_units([], CFG) == []


def _table(rows: int, caption: str = "Table 1.1: Demo") -> Block:
    lines = ["| k | v |", "| --- | --- |"] + [f"| r{i} | {words(3)} |" for i in range(rows)]
    return Block("table", caption=caption, raw="\n".join(lines))


def test_small_table_is_one_chunk_with_caption():
    chunks = chunk_table(_table(2), CFG, count_words)
    assert len(chunks) == 1
    assert chunks[0].startswith("Table 1.1: Demo\n\n| k | v |")


def test_large_table_splits_by_rows_and_repeats_header():
    table = _table(12)
    chunks = chunk_table(table, CFG, count_words)
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.startswith("Table 1.1: Demo\n\n| k | v |\n| --- | --- |")
        assert count_words(chunk) <= CFG.max_table_tokens + 8
    body_rows = [line for c in chunks for line in c.splitlines()[4:]]
    assert body_rows == table.raw.splitlines()[2:]


def test_diagram_chunk_carries_caption_and_plantuml_when_it_fits():
    block = Block("diagram", caption="Figure 4.1: Overview", figure_id="4.1", plantuml="@startuml\n@enduml\n")
    text, truncated = chunk_diagram(block, CFG, count_words)
    assert text == "Figure 4.1: Overview\n\n```plantuml\n@startuml\n@enduml\n```"
    assert truncated is False


def test_diagram_chunk_drops_plantuml_when_too_large_and_says_so():
    block = Block("diagram", caption="Figure 4.1: Overview", figure_id="4.1",
                  plantuml="@startuml\n" + words(100) + "\n@enduml\n")
    assert chunk_diagram(block, CFG, count_words) == ("Figure 4.1: Overview", True)


def test_diagram_without_caption_falls_back_to_figure_id():
    block = Block("diagram", figure_id="9.9")
    assert chunk_diagram(block, CFG, count_words) == ("Figure 9.9", False)
