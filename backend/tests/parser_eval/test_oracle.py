import docx

from app.parser_eval.oracle import expected_content, words

from ..ingestion.helpers import make_pdf


def test_words_ignore_case_punctuation_and_markdown_syntax():
    assert words("## The *Brake-Req* | 10 ms!") == ["the", "brake", "req", "10", "ms"]


def test_docx_oracle_reads_tables_and_body_words(tmp_path):
    document = docx.Document()
    document.add_paragraph("Intro paragraph")
    table = document.add_table(rows=2, cols=2)
    for r, row in enumerate((("Signal", "Limit"), ("BrakeReq", "10 ms"))):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    path = tmp_path / "a.docx"
    document.save(path)

    expected = expected_content(path)
    assert expected.tables == [[["Signal", "Limit"], ["BrakeReq", "10 ms"]]]
    assert expected.words["brakereq"] == 1 and expected.words["intro"] == 1


def test_docx_oracle_counts_merged_cell_once(tmp_path):
    document = docx.Document()
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Merged"
    path = tmp_path / "m.docx"
    document.save(path)
    assert expected_content(path).tables == [[["Merged"]]]


def test_markdown_oracle_finds_pipe_tables_and_skips_separator(tmp_path):
    path = tmp_path / "s.md"
    path.write_text("# T\n\ntext\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n\nmore\n", encoding="utf-8")
    assert expected_content(path).tables == [[["a", "b"], ["1", "2"]]]


def test_pdf_oracle_drops_repeating_furniture_and_lists_it(tmp_path):
    bodies = ["alpha", "bravo", "charlie", "delta"]
    pages = [f"Running header\nBody {b} text" for b in bodies]
    path = make_pdf(tmp_path / "f.pdf", pages)
    expected = expected_content(path)
    assert "running" not in expected.words
    assert expected.words["body"] == 4 and expected.words["charlie"] == 1
    assert any("Running header" in drop for drop in expected.allowed_drops)


def test_pdf_pages_before_the_first_outline_entry_are_allowed_drops(tmp_path):
    import pymupdf

    path = make_pdf(tmp_path / "o.pdf", ["Cover page words", "Legal disclaimer", "Real section text"])
    with pymupdf.open(path) as doc:
        doc.set_toc([[1, "1 Scope", 3]])
        doc.saveIncr()
    expected = expected_content(path)
    assert "cover" not in expected.words and expected.words["real"] == 1
    assert any("front matter" in drop for drop in expected.allowed_drops)
