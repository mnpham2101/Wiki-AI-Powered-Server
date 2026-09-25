from pathlib import Path

from app.parser_eval.corpus import build_corpus
from app.parser_eval.runner import evaluate_corpus, evaluate_file


def test_missing_file_is_skipped_not_failed(tmp_path):
    result = evaluate_file(tmp_path / "absent.pdf")
    assert result.skipped == "not available" and result.text is None


def test_refused_file_becomes_a_failed_result_with_the_reason(tmp_path):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"not a pdf")
    result = evaluate_file(bad)
    assert not result.verdict.passed and "ingest failed" in result.verdict.reasons[0]


def test_markdown_file_scores_full_recall(tmp_path):
    path = tmp_path / "s.md"
    path.write_text("# T\n\n## 1 A\n\nThe unit shall start.\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n",
                    encoding="utf-8")
    result = evaluate_file(path)
    assert result.verdict.passed and result.text.recall == 1.0 and result.tables.cell_recall == 1.0


def test_corpus_evaluation_returns_one_result_per_file(tmp_path):
    fixtures = build_corpus(tmp_path)
    results = evaluate_corpus([f.path for f in fixtures])
    assert [r.name for r in results] == [f.name for f in fixtures]
