import json
from pathlib import Path

import pytest

from app.chunking import ChunkConfig, chunk_markdown
from app.chunking.__main__ import main
from app.chunking._verify import verify_coverage

from .sample_markdown import SAMPLE

SAMPLE_PDFS = Path(__file__).resolve().parents[4] / "tmp"


def test_sample_markdown_is_fully_covered():
    assert verify_coverage(SAMPLE, chunk_markdown(SAMPLE)) == []


def test_dropping_a_chunk_is_detected():
    chunks = chunk_markdown(SAMPLE)
    missing = verify_coverage(SAMPLE, [c for c in chunks if c.chunk_type != "table"])
    assert "| SCL | Serial Clock |" in missing


def test_line_cut_by_size_splitting_is_still_covered():
    sentences = " ".join(f"Sentence number {i} is here." for i in range(60))
    md = f"# T\n\n## 1 A\n\n{sentences}\n"
    chunks = chunk_markdown(md, ChunkConfig(target_tokens=40, max_tokens=60, min_tokens=5))
    assert len(chunks) > 1
    assert verify_coverage(md, chunks) == []


def test_plantuml_kept_only_in_metadata_counts_as_carried():
    plantuml = "@startuml\n" + "\n".join(f"rectangle \"Box {i}\"" for i in range(400)) + "\n@enduml\n"
    md = f"# T\n\n## 1 A\n\n![Figure 1.1](f.svg)\n\n```plantuml\n{plantuml}```\n\nFigure 1.1: Big\n"
    chunks = chunk_markdown(md)
    assert chunks[0].plantuml_truncated is True
    assert verify_coverage(md, chunks) == []


def test_glyph_only_widget_bullets_are_dropped_not_reported():
    md = "# T\n\n## 1 A\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n\n- ▽\n\n- △\n\n| c | d |\n| --- | --- |\n| 3 | 4 |\n"
    chunks = chunk_markdown(md)
    assert [c.chunk_type for c in chunks] == ["table", "table"]
    assert verify_coverage(md, chunks) == []


def test_cli_writes_jsonl_and_verifies(tmp_path, capsys):
    md_path, out_path = tmp_path / "doc.md", tmp_path / "chunks.jsonl"
    md_path.write_text(SAMPLE, encoding="utf-8")
    assert main(["chunk", str(md_path), str(out_path), "--verify"]) == 0
    rows = [json.loads(line) for line in out_path.read_text(encoding="utf-8").splitlines()]
    assert [r["chunk_type"] for r in rows] == ["text", "text", "table", "text", "diagram"]
    assert rows[2]["embedding_text"].startswith("[Requirements on Demo Driver > 3 Acronyms]")
    output = capsys.readouterr().out
    assert "VERIFY OK" in output and "table" in output


@pytest.mark.skipif(not (SAMPLE_PDFS / "AUTOSAR_CP_RS_I2CDriver.pdf").exists(), reason="sample PDFs not present")
@pytest.mark.parametrize("name", ["AUTOSAR_CP_RS_I2CDriver", "AUTOSAR_CP_RS_ADCDriver"])
def test_no_content_lost_on_real_documents(name):
    fitz = pytest.importorskip("fitz")
    from app.parsers.autosar_pdf import build_markdown

    with fitz.open(SAMPLE_PDFS / f"{name}.pdf") as doc:
        markdown = build_markdown(doc)
    chunks = chunk_markdown(markdown)
    assert {c.chunk_type for c in chunks} >= {"text", "table"}
    assert verify_coverage(markdown, chunks) == []
    assert sum(len(c.requirement_ids) for c in chunks) == sum(
        1 for line in markdown.splitlines() if line.startswith("[") and line.rstrip().endswith("⌈"))
