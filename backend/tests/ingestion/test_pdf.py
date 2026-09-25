import pymupdf
import pytest

from app.chunking import chunk_markdown
from app.ingestion import IngestionError
from app.ingestion.canonical import ensure_header
from app.ingestion.parsers.pdf import parse_pdf


def _draw_table(page, x, y, rows, col_width=110, row_height=24):
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            rect = pymupdf.Rect(x + c * col_width, y + r * row_height,
                                x + (c + 1) * col_width, y + (r + 1) * row_height)
            page.draw_rect(rect, width=0.8)
            page.insert_text((rect.x0 + 5, rect.y0 + 16), value, fontsize=10)


def _make(path, pages: int = 3, furniture: bool = True):
    doc = pymupdf.open()
    for n in range(1, pages + 1):
        page = doc.new_page()
        if furniture:
            page.insert_text((72, 30), "ACME Confidential Spec", fontsize=9)
            page.insert_text((280, 820), f"Page {n} of {pages}", fontsize=9)
        if n == 1:
            page.insert_text((72, 100), "Brake Controller", fontsize=24)
            page.insert_text((72, 150), "1 Introduction", fontsize=16)
            page.insert_text((72, 190), "The controller shall react within 10 ms.", fontsize=11)
            page.insert_text((72, 240), "• first rule", fontsize=11)
            page.insert_text((72, 256), "• second rule", fontsize=11)
            page.insert_text((72, 310), "Table 1: Timing limits", fontsize=11)
            _draw_table(page, 72, 330, [("Signal", "Limit"), ("BrakeReq", "10 ms"), ("Speed", "5 ms")])
        else:
            page.insert_text((72, 100), f"Body text of page {n}.", fontsize=11)
    doc.save(path)
    doc.close()
    return path


def test_headings_bullets_and_table_in_reading_order(tmp_path):
    parsed = parse_pdf(_make(tmp_path / "a.pdf"))
    md = parsed.markdown
    order = [md.index(s) for s in ("# Brake Controller", "## 1 Introduction", "react within 10 ms",
                                   "- first rule", "Table 1: Timing limits", "| Signal | Limit |")]
    assert order == sorted(order)
    assert "- second rule" in md
    assert parsed.table_count == 1
    assert "| BrakeReq | 10 ms |" in md


def test_table_text_is_not_duplicated_as_prose(tmp_path):
    md = parse_pdf(_make(tmp_path / "a.pdf")).markdown
    assert md.count("BrakeReq") == 1


def test_running_headers_and_page_numbers_are_removed(tmp_path):
    md = parse_pdf(_make(tmp_path / "a.pdf")).markdown
    assert "ACME Confidential" not in md
    assert "Page 2 of 3" not in md
    assert "Body text of page 2." in md and "Body text of page 3." in md


def test_short_documents_keep_their_edge_text(tmp_path):
    md = parse_pdf(_make(tmp_path / "a.pdf", pages=2)).markdown
    assert "ACME Confidential Spec" in md


def test_output_chunks_with_a_table_chunk(tmp_path):
    parsed = parse_pdf(_make(tmp_path / "a.pdf"))
    chunks = chunk_markdown(ensure_header(parsed.markdown, parsed.title, "p1"))
    table = next(c for c in chunks if c.chunk_type == "table")
    assert table.caption == "Table 1: Timing limits"
    assert table.heading_path == ["Brake Controller", "1 Introduction"]
    assert chunks[0].doc_id == "p1"


def test_title_is_the_unique_largest_first_heading(tmp_path):
    assert parse_pdf(_make(tmp_path / "a.pdf")).title == "Brake Controller"


def test_pdf_without_text_layer_raises(tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    path = tmp_path / "scan.pdf"
    doc.save(path)
    doc.close()
    with pytest.raises(IngestionError, match="no text layer"):
        parse_pdf(path)


def test_blank_page_among_text_pages_warns(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "content", fontsize=11)
    doc.new_page()
    path = tmp_path / "gap.pdf"
    doc.save(path)
    doc.close()
    parsed = parse_pdf(path)
    assert any("page(s) 2" in w for w in parsed.warnings)


def test_corrupt_pdf_raises(tmp_path):
    path = tmp_path / "bad.pdf"
    path.write_bytes(b"%PDF-1.7\nnot really")
    with pytest.raises(IngestionError, match="cannot read"):
        parse_pdf(path)
