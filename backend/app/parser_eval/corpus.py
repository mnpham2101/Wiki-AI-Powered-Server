"""Subtask 3: generated documents with known content that stress the parsers.

Files are built in code (python-docx, PyMuPDF, plain text), so the repository
holds no binaries. Each fixture names the trap it sets, so a failure says which
case broke.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import docx
import pymupdf


@dataclass
class Fixture:
    name: str
    path: Path
    trap: str


def build_corpus(directory: Path) -> list[Fixture]:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    return [Fixture(name, builder(directory / name), trap) for name, trap, builder in _BUILDERS]


def _fill(table, rows) -> None:
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            table.cell(r, c).text = value


def _docx_structure(path: Path) -> Path:
    document = docx.Document()
    document.add_heading("Brake Controller Requirements", level=0)
    document.add_heading("Timing", level=1)
    document.add_paragraph("The controller shall react within ten milliseconds.")
    document.add_heading("Signals", level=2)
    document.add_paragraph("Wheel speed sensor", style="List Bullet")
    document.add_paragraph("Brake pedal position", style="List Bullet")
    document.add_paragraph("Confirm the diagnostic session", style="List Number")
    table = document.add_table(rows=3, cols=3)
    _fill(table, [("Signal", "Unit", "Limit"), ("BrakeReq", "percent", "100"), ("WheelSpd", "kmh", "300")])
    document.add_paragraph("Closing remark after the table.")
    document.save(path)
    return path


def _docx_merged(path: Path) -> Path:
    document = docx.Document()
    document.add_heading("Merged Cells", level=1)
    table = document.add_table(rows=3, cols=3)
    _fill(table, [("Group", "Item", "Value"), ("Chassis", "Brake", "1"), ("", "Steering", "2")])
    table.cell(1, 0).merge(table.cell(2, 0))
    table.cell(0, 1).merge(table.cell(0, 2)).text = "Item and value"
    document.save(path)
    return path


def _docx_repeats(path: Path) -> Path:
    document = docx.Document()
    document.add_heading("Repeats", level=1)
    for _ in range(3):
        document.add_paragraph("The module shall log every fault.")
    for name in ("First", "Second"):
        table = document.add_table(rows=2, cols=2)
        _fill(table, [(f"{name} key", "Meaning"), (f"{name} entry", "Described here")])
        document.add_paragraph(f"Text after the {name.lower()} table.")
    document.save(path)
    return path


def _docx_nested(path: Path) -> Path:
    document = docx.Document()
    document.add_heading("Nested Table", level=1)
    outer = document.add_table(rows=1, cols=2)
    outer.cell(0, 0).text = "Outer label"
    inner = outer.cell(0, 1).add_table(rows=1, cols=2)
    _fill(inner, [("Inner alpha", "Inner beta")])
    document.save(path)
    return path


def _pdf(path: Path, pages: list[Callable[[pymupdf.Page], None]]) -> Path:
    doc = pymupdf.open()
    for draw in pages:
        draw(doc.new_page())
    doc.save(path)
    doc.close()
    return path


def _pdf_furniture(path: Path) -> Path:
    def page(n: int, body: str) -> Callable[[pymupdf.Page], None]:
        def draw(p: pymupdf.Page) -> None:
            p.insert_text((72, 40), "ACME Confidential Specification", fontsize=9)
            p.insert_text((72, 100), body, fontsize=11)
            p.insert_text((280, 800), f"Page {n} of 4", fontsize=9)
        return draw

    bodies = ["The gateway shall forward frames.", "The gateway shall drop malformed frames.",
              "Timeouts are reported as diagnostic events.", "Recovery restarts the affected channel."]
    return _pdf(path, [page(i + 1, b) for i, b in enumerate(bodies)])


def _pdf_table(path: Path) -> Path:
    def draw(p: pymupdf.Page) -> None:
        p.insert_text((72, 80), "Interface limits", fontsize=14)
        p.insert_text((72, 110), "The table below lists the limits.", fontsize=11)
        rows = [("Signal", "Unit", "Limit"), ("BrakeReq", "percent", "100"), ("WheelSpd", "kmh", "300")]
        x0, y0, cw, rh = 72, 130, 120, 24
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                cell = pymupdf.Rect(x0 + c * cw, y0 + r * rh, x0 + (c + 1) * cw, y0 + (r + 1) * rh)
                p.draw_rect(cell, width=0.8)
                p.insert_textbox(cell + (4, 4, -2, 0), value, fontsize=10)
        p.insert_text((72, 230), "Values above the limit are rejected.", fontsize=11)
    return _pdf(path, [draw])


def _pdf_columns(path: Path) -> Path:
    def draw(p: pymupdf.Page) -> None:
        left = "Left column opens the argument. It continues with detail about startup."
        right = "Right column concludes the argument. It finishes with detail about shutdown."
        p.insert_textbox(pymupdf.Rect(72, 80, 280, 300), left, fontsize=11)
        p.insert_textbox(pymupdf.Rect(310, 80, 520, 300), right, fontsize=11)
    return _pdf(path, [draw])


def _markdown(path: Path) -> Path:
    path.write_text(
        "# Notes\n\n## 1 Scope\n\nThe tool shall parse files.\n\n"
        "- top item\n  - nested item\n    - deeper item\n\n"
        "| Key | Meaning |\n| --- | --- |\n| alpha | first letter |\n| omega | last letter |\n\n"
        "Closing paragraph.\n", encoding="utf-8")
    return path


def _text(path: Path) -> Path:
    path.write_text("Plain notes without headings.\n\nSecond paragraph mentions torque limits.\n",
                    encoding="utf-8")
    return path


# (file name, the trap it sets, builder)
_BUILDERS: list[tuple[str, str, Callable[[Path], Path]]] = [
    ("docx_structure.docx", "headings, bullet and numbered lists, a table between paragraphs", _docx_structure),
    ("docx_merged_cells.docx", "vertically and horizontally merged cells", _docx_merged),
    ("docx_repeats.docx", "a sentence repeated three times, two tables with paragraphs between", _docx_repeats),
    ("docx_nested_table.docx", "a table nested inside a table cell", _docx_nested),
    ("pdf_furniture.pdf", "repeating header and page-number footer on every page", _pdf_furniture),
    ("pdf_table.pdf", "a ruled table between paragraphs", _pdf_table),
    ("pdf_columns.pdf", "two text columns side by side", _pdf_columns),
    ("markdown_nested.md", "nested list and a pipe table", _markdown),
    ("plain_notes.txt", "text with no headings", _text),
]
