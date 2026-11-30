from app.chunking import ChunkConfig, chunk_markdown

from .sample_markdown import SAMPLE


def count_words(text: str) -> int:
    return len(text.split())


def test_chunk_types_and_document_order():
    chunks = chunk_markdown(SAMPLE, count_tokens=count_words)
    assert [c.chunk_type for c in chunks] == ["text", "text", "table", "text", "diagram"]
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert [c.chunk_id for c in chunks] == [f"1100:{i:04d}" for i in range(len(chunks))]


def test_every_chunk_carries_document_metadata():
    for chunk in chunk_markdown(SAMPLE, count_tokens=count_words):
        assert (chunk.doc_id, chunk.release, chunk.status) == ("1100", "R25-11", "published")
        assert chunk.document_title == "Requirements on Demo Driver"
        assert chunk.entities == ["Demo Driver module"]
        assert chunk.token_count == count_words(chunk.text)


def test_embedding_text_starts_with_heading_path():
    table = next(c for c in chunk_markdown(SAMPLE, count_tokens=count_words) if c.chunk_type == "table")
    assert table.embedding_text.startswith("[Requirements on Demo Driver > 3 Acronyms]\nTable 3.1:")
    assert (table.table_id, table.section_number) == ("3.1", "3")


def test_requirements_kept_atomic_with_their_ids():
    requirements = chunk_markdown(SAMPLE, count_tokens=count_words)[3]
    assert requirements.requirement_ids == ["CP_RS_DEMO_00001", "CP_RS_DEMO_00002"]
    assert requirements.text.count("⌈") == requirements.text.count("⌋") == 2


def test_diagram_chunk_metadata_and_related_text_chunk():
    chunks = chunk_markdown(SAMPLE, count_tokens=count_words)
    diagram = chunks[-1]
    assert (diagram.figure_id, diagram.svg_path) == ("4.1", "demo-figure-4.1.svg")
    assert "rectangle \"Driver\" as n1" in diagram.plantuml
    assert diagram.related_chunk_ids == [chunks[3].chunk_id]


def test_table_is_related_to_neighbours_in_same_section_only():
    chunks = chunk_markdown(SAMPLE, count_tokens=count_words)
    table = chunks[2]
    assert table.related_chunk_ids == []  # neighbouring text chunks are in other sections


def test_undersized_text_merges_with_sibling_but_not_across_parent():
    md = "# T\n\n## 1 Parent\n\n### 1.1 A\n\nshort a.\n\n### 1.2 B\n\nshort b.\n\n## 2 Other\n\nshort c.\n"
    chunks = chunk_markdown(md, ChunkConfig(target_tokens=50, min_tokens=10), count_words)
    assert [c.text for c in chunks] == ["short a.\n\n### 1.2 B\n\nshort b.", "short c."]
    assert chunks[0].merged_headings == ["1.2 B"]
    assert chunks[0].heading_path[-1] == "1.1 A"


def test_undersized_text_is_not_merged_into_a_table():
    md = "# T\n\n## 1 A\n\nshort.\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n"
    assert [c.chunk_type for c in chunk_markdown(md, count_tokens=count_words)] == ["text", "table"]


def test_long_section_is_cut_with_overlap_and_keeps_its_heading_path():
    paragraphs = "\n\n".join(" ".join(f"p{i}w{j}" for j in range(30)) for i in range(6))
    chunks = chunk_markdown(f"# T\n\n## 1 Long\n\n{paragraphs}\n",
                            ChunkConfig(target_tokens=70, max_tokens=120, min_tokens=5, overlap_ratio=0.5),
                            count_words)
    assert len(chunks) > 1
    assert all(c.heading_path == ["T", "1 Long"] for c in chunks)
    assert chunks[0].overlap_chars == 0
    assert all(c.overlap_chars > 0 for c in chunks[1:])


def test_empty_and_heading_only_documents_give_no_chunks():
    assert chunk_markdown("") == []
    assert chunk_markdown("# Title\n\n*Release R1 - published - Document ID 9*\n") == []
