import docx
import pytest

from app.chunking import chunk_markdown
from app.ingestion import DocFormat, IngestionError
from app.ingestion.canonical import ensure_header
from app.ingestion.parsers._table import rows_to_markdown
from app.ingestion.parsers.docx import parse_docx


def _build(path, fill):
    document = docx.Document()
    fill(document)
    document.save(path)
    return path


def _sample(document):
    document.add_paragraph("Brake Controller Requirements", style="Title")
    document.add_heading("Introduction", level=1)
    document.add_paragraph("The controller shall react within 10 ms.")
    document.add_heading("Timing", level=2)
    document.add_paragraph("Table 1: Timing limits")
    table = document.add_table(rows=3, cols=2)
    for row, values in enumerate([("Signal", "Limit"), ("BrakeReq", "10 ms"), ("Pipe|Test", "5 ms")]):
        for col, value in enumerate(values):
            table.cell(row, col).text = value
    document.add_paragraph("Closing remark after the table.")


def test_headings_text_and_tables_in_body_order(tmp_path):
    parsed = parse_docx(_build(tmp_path / "a.docx", _sample))
    md = parsed.markdown
    assert parsed.format == DocFormat.DOCX
    assert parsed.title == "Brake Controller Requirements"
    assert parsed.table_count == 1
    order = [md.index(s) for s in ("# Brake", "## Introduction", "### Timing", "Table 1: Timing limits",
                                   "| Signal | Limit |", "Closing remark")]
    assert order == sorted(order)
    assert "| Pipe\\|Test | 5 ms |" in md


def test_output_chunks_into_text_and_table(tmp_path):
    parsed = parse_docx(_build(tmp_path / "a.docx", _sample))
    chunks = chunk_markdown(ensure_header(parsed.markdown, parsed.title, "d1"))
    table = next(c for c in chunks if c.chunk_type == "table")
    assert table.caption == "Table 1: Timing limits"
    assert table.heading_path[-1] == "Timing"
    assert any("react within 10 ms" in c.text for c in chunks if c.chunk_type == "text")


def test_lists_become_bullets(tmp_path):
    def fill(document):
        document.add_paragraph("Rules:")
        document.add_paragraph("first rule", style="List Bullet")
        document.add_paragraph("second rule", style="List Bullet")
    md = parse_docx(_build(tmp_path / "l.docx", fill)).markdown
    assert "- first rule\n\n- second rule" in md


def test_merged_cells_repeat_their_text(tmp_path):
    def fill(document):
        table = document.add_table(rows=2, cols=3)
        table.cell(0, 0).text = "Head"
        table.cell(0, 1).text = "B"
        table.cell(0, 2).text = "C"
        merged = table.cell(1, 0).merge(table.cell(1, 1))
        merged.text = "spanning"
        table.cell(1, 2).text = "end"
    md = parse_docx(_build(tmp_path / "m.docx", fill)).markdown
    assert "| spanning | spanning | end |" in md


def test_rows_to_markdown_pads_and_escapes():
    assert rows_to_markdown([["a", "b"], ["1"]]) == "| a | b |\n| --- | --- |\n| 1 |  |"
    assert rows_to_markdown([]) == ""


def test_no_heading_document_gets_file_name_title(tmp_path):
    parsed = parse_docx(_build(tmp_path / "plain-notes.docx", lambda d: d.add_paragraph("Just text.")))
    assert parsed.title == "plain-notes"
    assert parsed.markdown == "Just text."


def test_empty_document_raises(tmp_path):
    with pytest.raises(IngestionError, match="no text"):
        parse_docx(_build(tmp_path / "e.docx", lambda d: None))


def test_corrupt_docx_raises(tmp_path):
    bad = tmp_path / "bad.docx"
    bad.write_bytes(b"PK\x03\x04broken")
    with pytest.raises(IngestionError, match="cannot read"):
        parse_docx(bad)


def test_nested_table_text_stays_in_its_cell(tmp_path):
    def fill(document):
        document.add_heading("Nested", level=1)
        outer = document.add_table(rows=1, cols=2)
        outer.cell(0, 0).text = "Outer label"
        inner = outer.cell(0, 1).add_table(rows=2, cols=2)
        for r, row in enumerate((("Inner alpha", "Inner beta"), ("Inner gamma", "Inner delta"))):
            for c, value in enumerate(row):
                inner.cell(r, c).text = value

    parsed = parse_docx(_build(tmp_path / "n.docx", fill))
    for word in ("Outer label", "Inner alpha", "Inner beta", "Inner gamma", "Inner delta"):
        assert word in parsed.markdown
    assert parsed.table_count == 1 and not parsed.warnings
