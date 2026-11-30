from app.parser_eval.__main__ import main
from app.parser_eval.metrics import FileVerdict, TableScore, TextScore
from app.parser_eval.report import render_report
from app.parser_eval.runner import FileResult


def _result(name, passed=True, skipped=""):
    if skipped:
        return FileResult(name=name, skipped=skipped)
    return FileResult(name=name, format="docx", verdict=FileVerdict(passed, [] if passed else ["text recall 0.5"]),
                      text=TextScore(10, 10 if passed else 5, ["alpha"]), tables=TableScore(1, 1, 4, 4),
                      allowed_drops=["pages 1-2: front matter"], trap="a trap")


def test_report_summarises_and_marks_failures_and_skips():
    report = render_report([_result("a.docx"), _result("b.docx", passed=False)], [_result("c.pdf", skipped="not available")])
    assert "- Failed: 1" in report and "- Skipped (not available): 1" in report
    assert "**FAIL**" in report and "skipped: not available" in report
    assert "Allowed drop: pages 1-2: front matter." in report and "Trap: a trap." in report


def test_cli_writes_report_and_exit_code_reflects_the_result(tmp_path, capsys):
    out = tmp_path / "report.md"
    code = main(["prog", str(tmp_path / "absent.pdf"), "--out", str(out)])
    text = out.read_text(encoding="utf-8")
    assert "# Parser Test Report" in text and "docx_structure.docx" in text
    assert code == (1 if "**FAIL**" in text else 0)
