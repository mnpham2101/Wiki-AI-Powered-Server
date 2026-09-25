"""Shared by the DOCX and PDF parsers: turn table cells into a GFM pipe table."""
from __future__ import annotations


def clean_cell(text: str | None) -> str:
    """Collapse line breaks to spaces and escape pipes, without changing wording."""
    return " ".join((text or "").split()).replace("|", "\\|")


def rows_to_markdown(rows: list[list[str | None]]) -> str:
    """Render rows (first row = header) as a pipe table; short rows are padded.

    Returns an empty string when there is nothing to render.
    """
    cleaned = [[clean_cell(cell) for cell in row] for row in rows if row]
    if not cleaned:
        return ""
    width = max(len(row) for row in cleaned)
    padded = [row + [""] * (width - len(row)) for row in cleaned]
    lines = ["| " + " | ".join(row) + " |" for row in padded]
    lines.insert(1, "| " + " | ".join(["---"] * width) + " |")
    return "\n".join(lines)
