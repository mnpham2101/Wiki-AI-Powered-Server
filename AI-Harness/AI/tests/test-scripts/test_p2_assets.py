import runpy
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from p2_helpers import ASSETS


def test_all_assets_exist():
    names = {path.name for path in ASSETS.iterdir() if path.is_file()}
    assert {
        "drone-maintenance-guide.md",
        "cooling-loop-diagram.svg",
        "quarterly-safety-report.pdf",
        "harbor-ops-handbook.html",
        "website-lumen-tides.html",
    } <= names


def test_svg_asset_is_valid_xml():
    root = ET.parse(ASSETS / "cooling-loop-diagram.svg").getroot()
    assert root.tag == "{http://www.w3.org/2000/svg}svg"


def test_pdf_generator_builds_three_pages():
    script = Path(__file__).with_name("samples") / "make_mock_pdf.py"
    generator = runpy.run_path(str(script))
    pdf = generator["build_pdf"](generator["PAGES"])

    assert pdf.startswith(b"%PDF-1.4")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert len(PdfReader(BytesIO(pdf), strict=True).pages) == 3
    assert len(PdfReader(ASSETS / "quarterly-safety-report.pdf", strict=True).pages) == 3
