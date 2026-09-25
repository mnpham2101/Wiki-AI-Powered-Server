"""Manual verification CLI for the autosar_pdf parser.

Usage:
    python __main__.py <path/to/document.pdf> <output-dir>

Writes <output-dir>/<name>.md plus one <output-dir>/<name>-figure-<id>.svg
and .puml per diagram found. No content is fetched from the network - the PDF path
must already exist locally.
"""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from app.parsers.autosar_pdf import build_markdown, diagram_to_plantuml, diagram_to_svg, extract_diagrams
else:
    from . import build_markdown, diagram_to_plantuml, diagram_to_svg, extract_diagrams

import fitz


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2

    pdf_path, out_dir = Path(argv[1]), Path(argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf_path)
    try:
        svg_paths = _export_diagram_svgs(doc, pdf_path.stem, out_dir)
        markdown = build_markdown(doc, svg_paths)
    finally:
        doc.close()

    md_path = out_dir / f"{pdf_path.stem}.md"
    md_path.write_text(markdown, encoding="utf-8")
    print(f"Wrote {md_path}")
    return 0


def _export_diagram_svgs(doc: fitz.Document, stem: str, out_dir: Path) -> dict[str, str]:
    svg_paths: dict[str, str] = {}
    for diagram in extract_diagrams(doc):
        svg = diagram_to_svg(doc, diagram)
        svg_name = f"{stem}-figure-{diagram.diagram_id}.svg"
        (out_dir / svg_name).write_text(svg, encoding="utf-8")
        (out_dir / f"{stem}-figure-{diagram.diagram_id}.puml").write_text(diagram_to_plantuml(doc, diagram), encoding="utf-8")
        svg_paths[diagram.diagram_id] = svg_name
    return svg_paths


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
