"""Subtask 6: the guarantee that no text or table is lost, kept as tests."""
from pathlib import Path

import pytest

from app.ingestion import DocFormat
from app.ingestion import pipeline
from app.ingestion.models import ParsedDocument
from app.parser_eval.corpus import build_corpus
from app.parser_eval.runner import REAL_DOCUMENT_CONFIG, evaluate_file

SAMPLE_PDFS = Path(__file__).resolve().parents[4] / "tmp"


@pytest.fixture(scope="module")
def fixtures(tmp_path_factory):
    return build_corpus(tmp_path_factory.mktemp("golden"))


def test_every_golden_fixture_is_lossless(fixtures):
    failures = {}
    for fixture in fixtures:
        result = evaluate_file(fixture.path, trap=fixture.trap)
        if not result.verdict.passed:
            failures[fixture.name] = (fixture.trap, result.verdict.reasons)
    assert not failures


def test_the_check_detects_a_parser_that_drops_tables(fixtures, monkeypatch):
    """A detector that never fails proves nothing: break a parser on purpose."""
    def lossy_docx(path, config):
        from app.ingestion.parsers.docx import parse_docx

        parsed = parse_docx(path)
        kept = [b for b in parsed.markdown.split("\n\n") if not b.startswith("|")]
        return ParsedDocument("\n\n".join(kept), DocFormat.DOCX, parsed.title, 0, parsed.warnings)

    monkeypatch.setitem(pipeline.PARSERS, DocFormat.DOCX, lossy_docx)
    fixture = next(f for f in fixtures if f.name == "docx_structure.docx")
    result = evaluate_file(fixture.path)
    assert not result.verdict.passed
    assert any("table" in reason for reason in result.verdict.reasons)


def test_the_check_detects_a_parser_that_drops_paragraphs(fixtures, monkeypatch):
    def lossy_text(path, config):
        text = path.read_text(encoding="utf-8").split("\n\n")[0]
        return ParsedDocument(text, DocFormat.TEXT, path.stem)

    monkeypatch.setitem(pipeline.PARSERS, DocFormat.TEXT, lossy_text)
    fixture = next(f for f in fixtures if f.name == "plain_notes.txt")
    result = evaluate_file(fixture.path)
    assert not result.verdict.passed and "torque" in result.text.missing_sample


@pytest.mark.skipif(not SAMPLE_PDFS.is_dir(), reason="AUTOSAR sample PDFs (tmp/) not available")
@pytest.mark.parametrize("name", ["AUTOSAR_CP_RS_ADCDriver.pdf", "AUTOSAR_CP_RS_I2CDriver.pdf"])
def test_real_autosar_pdfs_meet_the_real_document_mark(name):
    path = SAMPLE_PDFS / name
    if not path.exists():
        pytest.skip(f"{name} not available")
    result = evaluate_file(path, REAL_DOCUMENT_CONFIG)
    assert result.verdict.passed, result.verdict.reasons
