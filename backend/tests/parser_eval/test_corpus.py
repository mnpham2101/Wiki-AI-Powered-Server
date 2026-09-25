from app.parser_eval.corpus import build_corpus
from app.parser_eval.oracle import expected_content


def test_corpus_builds_every_format_with_a_named_trap(tmp_path):
    fixtures = build_corpus(tmp_path)
    assert {f.path.suffix for f in fixtures} == {".docx", ".pdf", ".md", ".txt"}
    assert all(f.path.stat().st_size > 0 and f.trap for f in fixtures)


def test_corpus_files_carry_the_content_the_traps_promise(tmp_path):
    by_name = {f.name: expected_content(f.path) for f in build_corpus(tmp_path)}
    assert len(by_name["docx_repeats.docx"].tables) == 2
    assert by_name["docx_repeats.docx"].words["log"] == 3
    assert len(by_name["docx_nested_table.docx"].tables) == 1
    assert by_name["pdf_furniture.pdf"].allowed_drops  # header and page numbers found
    assert by_name["pdf_columns.pdf"].words["shutdown"] == 1
    assert by_name["markdown_nested.md"].tables
