import pytest

from app.chunking import chunk_markdown
from app.ingestion import DocFormat, IngestionError
from app.ingestion.canonical import content_hash, count_pipe_tables, ensure_header
from app.ingestion.parsers.plain import read_markdown, read_text


def test_ensure_header_prepends_title_and_release_line():
    out = ensure_header("Some text.", "notes", "abc123")
    assert out.startswith("# notes\n\n*Release n/a - imported - Document ID abc123*\n\nSome text.")


def test_ensure_header_keeps_existing_title():
    out = ensure_header("# My Doc\n\n## 1 Intro\n\nText.", "file", "abc123")
    assert out.splitlines()[:3] == ["# My Doc", "", "*Release n/a - imported - Document ID abc123*"]
    assert out.count("# My Doc") == 1


def test_ensure_header_is_a_no_op_on_canonical_markdown():
    canonical = "# T\n\n*Release R25-11 - published - Document ID 1100*\n\n## 1 A\n\nx"
    assert ensure_header(canonical, "file", "zzz") == canonical


def test_content_hash_depends_on_content_only():
    assert content_hash(b"same") == content_hash(b"same")
    assert content_hash(b"same") != content_hash(b"other")
    assert len(content_hash(b"x")) == 12


def test_count_pipe_tables():
    md = "| a | b |\n| --- | --- |\n| 1 | 2 |\n\ntext | not a table\n\n| c |\n|:---|\n| 3 |"
    assert count_pipe_tables(md) == 2


def test_read_markdown_keeps_structure_and_counts_tables(tmp_path):
    path = tmp_path / "spec.md"
    path.write_bytes(b"# Spec\r\n\r\n## 1 Intro\r\n\r\n| a | b |\r\n| --- | --- |\r\n| 1 | 2 |\r\n")
    parsed = read_markdown(path)
    assert parsed.format == DocFormat.MARKDOWN
    assert parsed.title == "Spec"
    assert parsed.table_count == 1
    assert "\r" not in parsed.markdown


def test_read_text_titles_after_file_name_and_chunks(tmp_path):
    path = tmp_path / "meeting-notes.txt"
    path.write_text("First line.\n\nSecond paragraph.", encoding="utf-8")
    parsed = read_text(path)
    assert parsed.title == "meeting-notes"
    chunks = chunk_markdown(ensure_header(parsed.markdown, parsed.title, "id1"))
    assert chunks and chunks[0].doc_id == "id1"
    assert "Second paragraph." in chunks[0].text


def test_non_utf8_falls_back_with_warning(tmp_path):
    path = tmp_path / "old.txt"
    path.write_bytes("caf\xe9 au lait".encode("cp1252"))
    parsed = read_text(path)
    assert "café au lait" in parsed.markdown
    assert any("Windows-1252" in w for w in parsed.warnings)


def test_bom_is_stripped(tmp_path):
    path = tmp_path / "bom.md"
    path.write_bytes(b"\xef\xbb\xbf# Title\n\ntext")
    assert read_markdown(path).markdown.startswith("# Title")


def test_whitespace_only_file_raises(tmp_path):
    path = tmp_path / "blank.txt"
    path.write_text("  \n\n ", encoding="utf-8")
    with pytest.raises(IngestionError, match="no text"):
        read_text(path)
