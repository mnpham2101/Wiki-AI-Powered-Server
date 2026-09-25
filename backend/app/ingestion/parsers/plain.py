"""Subtask 2: the simplest parsers, for Markdown and plain-text files."""
from __future__ import annotations

from pathlib import Path

from ..canonical import count_pipe_tables, first_title
from ..models import DocFormat, IngestionError, ParsedDocument


def read_markdown(path: Path) -> ParsedDocument:
    """Read a Markdown file as-is; its own headings and tables are kept."""
    text, warnings = _read_text(Path(path))
    title = first_title(text) or Path(path).stem
    return ParsedDocument(text, DocFormat.MARKDOWN, title, count_pipe_tables(text), warnings)


def read_text(path: Path) -> ParsedDocument:
    """Read a plain-text file. It has no headings, so the pipeline titles it
    after the file name (see `ensure_header`)."""
    text, warnings = _read_text(Path(path))
    return ParsedDocument(text, DocFormat.TEXT, Path(path).stem, 0, warnings)


def _read_text(path: Path) -> tuple[str, list[str]]:
    """UTF-8 (BOM tolerated) with a Windows-1252 fallback; newlines normalised."""
    data = path.read_bytes()
    warnings: list[str] = []
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
        warnings.append(f"{path.name}: not valid UTF-8, decoded as Windows-1252")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise IngestionError(f"{path.name}: the file has no text")
    return text, warnings
