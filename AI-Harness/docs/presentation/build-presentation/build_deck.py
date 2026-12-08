#!/usr/bin/env python3
"""Build an HTML slide deck from a Markdown source.

Usage:
    python build-presentation/build_deck.py [source.md] [output.html]

Defaults: ../AI_Lvl1-presentation.md -> ../AI_Lvl1-presentation.html.
Styling comes from style.css in this folder. The Markdown -> slide
conversion uses the md2deck package in this folder (self-contained,
no dependency outside this repository); syntax is described in template.md.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from md2deck import deck
from md2deck import helpers  # noqa: E402


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "AI_Lvl1-presentation.md"
    output = Path(sys.argv[2]) if len(sys.argv) > 2 else source.with_suffix(".html")
    if not source.exists():
        sys.exit(f"error: source not found: {source}")
    style_css = (HERE / "style.css").read_text(encoding="utf-8")
    html_text = deck.convert_markdown_to_html(
        source.read_text(encoding="utf-8"), base_dir=source.parent, style_css=style_css
    )
    helpers.ensure_parent_dir(output)
    output.write_text(html_text, encoding="utf-8")
    print(f"{source} -> {output}")


if __name__ == "__main__":
    main()
