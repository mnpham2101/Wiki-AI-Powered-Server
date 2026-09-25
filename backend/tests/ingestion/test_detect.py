import zipfile

import pytest

from app.ingestion import DocFormat, IngestionConfig, IngestionError, detect_format

from .helpers import make_pdf


def test_markdown_and_text_by_extension(tmp_path):
    (tmp_path / "a.md").write_text("# T\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("hello", encoding="utf-8")
    assert detect_format(tmp_path / "a.md") == DocFormat.MARKDOWN
    assert detect_format(tmp_path / "b.txt") == DocFormat.TEXT


def test_generic_pdf(tmp_path):
    assert detect_format(make_pdf(tmp_path / "x.pdf", ["plain page"])) == DocFormat.PDF


def test_autosar_cover_routes_to_autosar_parser(tmp_path):
    pdf = make_pdf(tmp_path / "spec.pdf", ["Document Identification No 1100"])
    assert detect_format(pdf) == DocFormat.AUTOSAR_PDF


def test_renamed_pdf_is_detected_by_content(tmp_path):
    pdf = make_pdf(tmp_path / "x.pdf", ["plain page"])
    assert detect_format(pdf.rename(tmp_path / "notes.txt")) == DocFormat.PDF


def test_docx_by_magic_bytes(tmp_path):
    import docx
    path = tmp_path / "d.docx"
    document = docx.Document()
    document.add_paragraph("hi")
    document.save(path)
    assert detect_format(path) == DocFormat.DOCX
    assert detect_format(path.rename(tmp_path / "d.bin")) == DocFormat.DOCX


@pytest.mark.parametrize("name,content,reason", [
    ("empty.md", b"", "empty"),
    ("fake.pdf", b"not a pdf", "not a valid PDF"),
    ("fake.docx", b"not a docx", "not a valid DOCX"),
    ("bin.txt", b"abc\x00def", "binary"),
    ("sheet.xlsx", b"whatever", "unsupported"),
    ("noext", b"whatever", "unsupported"),
])
def test_bad_files_raise_with_reason(tmp_path, name, content, reason):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(IngestionError, match=reason):
        detect_format(path)


def test_zip_that_is_not_docx_raises(tmp_path):
    path = tmp_path / "a.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("x.txt", "y")
    with pytest.raises(IngestionError, match="not a Word"):
        detect_format(path)


def test_truncated_pdf_raises(tmp_path):
    path = tmp_path / "cut.pdf"
    path.write_bytes(b"%PDF-1.7\ngarbage")
    with pytest.raises(IngestionError, match="cannot read"):
        detect_format(path)


def test_missing_file_and_size_limit(tmp_path):
    with pytest.raises(IngestionError, match="not found"):
        detect_format(tmp_path / "nope.md")
    big = tmp_path / "big.md"
    big.write_text("x" * 100, encoding="utf-8")
    with pytest.raises(IngestionError, match="exceeds"):
        detect_format(big, IngestionConfig(max_file_bytes=10))
