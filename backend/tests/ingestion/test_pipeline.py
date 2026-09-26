import shutil
from pathlib import Path

import docx
import pytest

from app.ingestion import DocFormat, IngestionConfig, IngestionError, ingest_document

from .helpers import make_pdf

SAMPLE_PDFS = Path(__file__).resolve().parents[4] / "tmp"
I2C_PDF = SAMPLE_PDFS / "AUTOSAR_CP_RS_I2CDriver.pdf"


def _docx(path):
    document = docx.Document()
    document.add_heading("Timing", level=1)
    document.add_paragraph("The controller shall react within 10 ms.")
    table = document.add_table(rows=2, cols=2)
    for col, value in enumerate(("Signal", "Limit")):
        table.cell(0, col).text = value
    table.cell(1, 0).text = "BrakeReq"
    table.cell(1, 1).text = "10 ms"
    document.save(path)
    return path


def test_markdown_ingest_tags_every_chunk(tmp_path):
    path = tmp_path / "spec.md"
    path.write_text("# Spec\n\n## 1 Intro\n\nThe module shall start.\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n",
                    encoding="utf-8")
    result = ingest_document(path, "demo", "SWE.1")
    assert result.format == DocFormat.MARKDOWN
    assert result.counts_by_type == {"text": 1, "table": 1}
    assert {c.workspace_id for c in result.chunks} == {"demo"}
    assert {c.process_id for c in result.chunks} == {"SWE.1"}
    assert {c.source_filename for c in result.chunks} == {"spec.md"}
    assert {c.source_format for c in result.chunks} == {"markdown"}
    assert {c.doc_id for c in result.chunks} == {result.document_id}


def test_docx_ingest_produces_text_and_table_chunks(tmp_path):
    result = ingest_document(_docx(tmp_path / "t.docx"), "demo")
    assert result.format == DocFormat.DOCX
    assert result.counts_by_type["table"] == 1
    table = next(c for c in result.chunks if c.chunk_type == "table")
    assert "BrakeReq" in table.text and table.heading_path[-1] == "Timing"


def test_pdf_and_text_ingest(tmp_path):
    pdf = ingest_document(make_pdf(tmp_path / "a.pdf", ["Some body text here."]), "demo")
    assert pdf.format == DocFormat.PDF and pdf.counts_by_type == {"text": 1}
    txt_path = tmp_path / "notes.txt"
    txt_path.write_text("Plain notes.", encoding="utf-8")
    txt = ingest_document(txt_path, "demo")
    assert txt.chunks[0].heading_path == ["notes"]


def test_same_content_gives_same_ids_regardless_of_name(tmp_path):
    first = tmp_path / "one.docx"
    _docx(first)
    second = tmp_path / "renamed.docx"
    shutil.copy(first, second)
    a, b = ingest_document(first, "demo"), ingest_document(second, "demo")
    assert a.document_id == b.document_id
    assert [c.chunk_id for c in a.chunks] == [c.chunk_id for c in b.chunks]


def test_different_content_gets_a_different_document_id(tmp_path):
    (tmp_path / "a.txt").write_text("alpha", encoding="utf-8")
    (tmp_path / "b.txt").write_text("beta", encoding="utf-8")
    assert ingest_document(tmp_path / "a.txt", "w").document_id != ingest_document(tmp_path / "b.txt", "w").document_id


@pytest.mark.parametrize("workspace,process", [("../x", ""), ("", ""), ("a b", ""), ("ok", "../SWE"), ("ok", "SW/E")])
def test_unsafe_ids_are_rejected(tmp_path, workspace, process):
    (tmp_path / "a.txt").write_text("alpha", encoding="utf-8")
    with pytest.raises(IngestionError, match="invalid"):
        ingest_document(tmp_path / "a.txt", workspace, process)


def test_unsupported_file_raises_with_reason(tmp_path):
    (tmp_path / "sheet.xlsx").write_bytes(b"data")
    with pytest.raises(IngestionError, match="unsupported"):
        ingest_document(tmp_path / "sheet.xlsx", "demo")


def test_parser_crash_is_wrapped_not_leaked(tmp_path, monkeypatch):
    from app.ingestion import pipeline
    (tmp_path / "a.txt").write_text("alpha", encoding="utf-8")
    monkeypatch.setitem(pipeline.PARSERS, DocFormat.TEXT, lambda path, config: 1 / 0)
    with pytest.raises(IngestionError, match="parsing as text failed"):
        ingest_document(tmp_path / "a.txt", "demo")


def test_heading_only_document_raises(tmp_path):
    (tmp_path / "h.md").write_text("# Only a title\n\n## Empty section\n", encoding="utf-8")
    with pytest.raises(IngestionError, match="no content"):
        ingest_document(tmp_path / "h.md", "demo")


@pytest.mark.skipif(not I2C_PDF.exists(), reason="sample PDFs in tmp/ not available")
def test_autosar_pdf_routes_to_the_specialised_parser(tmp_path):
    result = ingest_document(I2C_PDF, "demo", "SYS.2", IngestionConfig(asset_dir=tmp_path / "svg"))
    assert result.format == DocFormat.AUTOSAR_PDF
    assert result.document_id and result.document_id != "doc"
    assert result.chunks[0].release and result.chunks[0].entities
    assert result.counts_by_type.get("text", 0) > 0
