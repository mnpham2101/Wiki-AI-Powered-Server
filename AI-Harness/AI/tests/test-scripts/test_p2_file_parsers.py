import json
import logging

import pytest

from ai_service.parsers import ParseError, UnsupportedFormatError, parse, registry
from ai_service.parsers.html_parser import parse_html
from ai_service.parsers.markdown_parser import parse_markdown
from ai_service.parsers.pdf_parser import parse_pdf
from ai_service.parsers.svg_parser import parse_svg
from p2_helpers import ASSETS, show


@pytest.mark.parametrize(("fixture", "file_type", "count", "expected"), [
    ("cooling-loop-diagram.svg", "svg", 1, "Coolant Loop CL-9"),
    ("drone-maintenance-guide.md", "md", 1, "MNT-7781"),
    ("quarterly-safety-report.pdf", "pdf", 3, "B-5519"),
    ("harbor-ops-handbook.html", "html", 1, "Dock 14 opens at 05:40"),
])
def test_registry_parses_samples(fixture, file_type, count, expected, caplog):
    caplog.set_level(logging.INFO, logger="ai.parsers")
    docs = parse(ASSETS / fixture)
    show(docs)

    assert len(docs) == count
    assert any(expected in doc.page_content for doc in docs)
    for page, doc in enumerate(docs):
        assert {key: doc.metadata[key] for key in ("source", "file_type", "page")} == {
            "source": fixture, "file_type": file_type, "page": page,
        }
        assert all(type(value) in {str, int} for value in doc.metadata.values())
    assert [record.message for record in caplog.records if record.name == "ai.parsers"] == [
        f"event=parse.done source={fixture} file_type={file_type} "
        f"documents={count} chars={sum(len(doc.page_content) for doc in docs)}"
    ]


def test_svg_extracts_title_description_and_tspan():
    doc, = parse_svg(ASSETS / "cooling-loop-diagram.svg")
    assert doc.page_content.startswith("SVG diagram: Coolant Loop CL-9")
    assert "maximum flow is 12.5 L/min" in doc.metadata["desc"]
    assert json.loads(doc.metadata["text_labels"])[:2] == ["Pump P-204", "1450 rpm"]


def test_empty_svg_logs_warning(tmp_path, caplog):
    path = tmp_path / "empty.svg"
    path.write_text("<svg><path /></svg>", encoding="utf-8")
    doc, = parse_svg(path)
    assert doc.page_content == ""
    assert "event=parse.empty source=empty.svg file_type=svg" in caplog.messages


@pytest.mark.parametrize("markup", ["<svg><text>open", "<html></html>"])
def test_invalid_svg_reports_parse_error(tmp_path, markup):
    path = tmp_path / "broken.svg"
    path.write_text(markup, encoding="utf-8")
    with pytest.raises(ParseError, match="invalid SVG broken.svg"):
        parse_svg(path)


def test_markdown_preserves_content_and_collects_metadata():
    path = ASSETS / "drone-maintenance-guide.md"
    doc, = parse_markdown(path)
    assert doc.page_content == path.read_text(encoding="utf-8")
    assert doc.metadata["title"] == "Skylark HX-42 Drone Maintenance Guide"
    assert doc.metadata["image_count"] == 2
    assert json.loads(doc.metadata["image_refs"]) == [
        {"alt": "Cooling loop diagram", "path": "cooling-loop-diagram.svg"},
        {"alt": "Battery bay photo", "path": "images/battery-bay-hx42.png"},
    ]
    assert doc.metadata["inline_svg_count"] == 1
    assert json.loads(doc.metadata["inline_svgs"]) == [
        "Airworthiness badge | Badge showing the HX-42 airworthiness status. | Airworthy until 2027-05-31"
    ]


def test_malformed_inline_svg_keeps_label(tmp_path):
    path = tmp_path / "report.markdown"
    path.write_text("Intro\n<svg><text>Gauge G-12</svg>\n", encoding="utf-8")
    doc, = parse(path)
    assert doc.metadata["title"] == ""
    assert json.loads(doc.metadata["inline_svgs"]) == ["Gauge G-12"]


def test_pdf_preserves_page_boundaries():
    first, second, third = parse_pdf(ASSETS / "quarterly-safety-report.pdf")
    assert "QSR-2026-Q3" in first.page_content
    assert "B-5519" in second.page_content
    assert "B-5519" not in first.page_content
    assert "AUD-8842" in third.page_content


def test_unreadable_pdf_reports_parse_error(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"this is not a PDF")
    with pytest.raises(ParseError, match="cannot read PDF"):
        parse_pdf(path)


def test_html_extracts_title_table_cells_and_footer():
    doc, = parse_html(ASSETS / "harbor-ops-handbook.html")
    assert doc.metadata["title"] == "Harborline Dock Operations Handbook"
    for text in ("Osprey-2", "18 tonnes", "0800-414-227"):
        assert text in doc.page_content


def test_html_entities_and_non_content_regions(tmp_path):
    path = tmp_path / "example.HTM"
    path.write_text(
        "<head><title> A &amp; B </title></head><body><script>ignored()</script>"
        "<style>ignored</style><p>Human &amp; machine</p></body>",
        encoding="utf-8",
    )
    doc, = parse(path)
    assert doc.metadata["title"] == "A & B"
    assert doc.page_content == "Human & machine"


def test_registry_routes_http_url(monkeypatch):
    monkeypatch.setattr(registry, "parse_website", lambda url: [url])
    assert parse("HTTPS://example.org/page") == ["HTTPS://example.org/page"]


def test_registry_lists_supported_formats():
    with pytest.raises(UnsupportedFormatError, match=r"unsupported file type '\.docx'.*\.pdf"):
        parse("document.docx")
