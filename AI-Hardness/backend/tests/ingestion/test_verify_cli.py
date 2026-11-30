import json

import pytest

from app.chunking import chunk_markdown
from app.ingestion import IngestionError, ingest_document, pipeline
from app.ingestion.__main__ import main
from app.ingestion.models import DocFormat, ParsedDocument

from .test_pipeline import I2C_PDF, _docx


def _write_md(tmp_path):
    path = tmp_path / "spec.md"
    path.write_text("# Spec\n\n## 1 Intro\n\nThe module shall start.\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n",
                    encoding="utf-8")
    return path


def test_lost_content_fails_the_ingest(tmp_path, monkeypatch):
    real = pipeline.chunk_markdown
    monkeypatch.setattr(pipeline, "chunk_markdown",
                        lambda md, cfg: [c for c in real(md, cfg) if c.chunk_type != "table"])
    with pytest.raises(IngestionError, match="lost between parsing and chunking"):
        ingest_document(_write_md(tmp_path), "demo")


def test_table_parsed_but_not_chunked_is_a_warning():
    from pathlib import Path
    chunks = chunk_markdown("# T\n\n*Release n/a - imported - Document ID x*\n\n## A\n\ntext body here.\n")
    parsed = ParsedDocument("", DocFormat.MARKDOWN, "T", table_count=2)
    warnings = pipeline._verify_ingest(Path("f.md"), parsed, "# T\n", chunks)
    assert "2 table(s)" in warnings[0]


def test_clean_ingest_has_no_verify_warnings(tmp_path):
    assert ingest_document(_docx(tmp_path / "t.docx"), "demo").warnings == []


def test_cli_prints_summary_and_writes_jsonl(tmp_path, capsys):
    out = tmp_path / "chunks.jsonl"
    code = main(["prog", str(_write_md(tmp_path)), "--workspace", "w1", "--process", "SWE.1", "--out", str(out)])
    text = capsys.readouterr().out
    assert code == 0
    assert "markdown" in text and "table" in text and "text" in text
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert {r["workspace_id"] for r in rows} == {"w1"} and rows[0]["source_filename"] == "spec.md"


def test_cli_reports_failure_with_exit_code_1(tmp_path, capsys):
    (tmp_path / "x.xlsx").write_bytes(b"data")
    assert main(["prog", str(tmp_path / "x.xlsx")]) == 1
    assert "INGEST FAILED" in capsys.readouterr().out


@pytest.mark.skipif(not I2C_PDF.exists(), reason="sample PDFs in tmp/ not available")
def test_real_autosar_pdf_passes_verification(tmp_path):
    result = ingest_document(I2C_PDF, "demo")
    assert result.chunks and result.warnings == []
