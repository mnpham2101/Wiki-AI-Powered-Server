"""Subtask 5: the single entry point, `ingest_document`."""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from app.chunking import Chunk, chunk_markdown
from app.chunking._verify import verify_coverage
from app.chunking.structure import split_by_structure

from .canonical import content_hash, ensure_header
from .detect import detect_format
from .models import DocFormat, IngestionConfig, IngestionError, IngestionResult, ParsedDocument
from .parsers.autosar import parse_autosar_pdf
from .parsers.docx import parse_docx
from .parsers.pdf import parse_pdf
from .parsers.plain import read_markdown, read_text

Parser = Callable[[Path, IngestionConfig], ParsedDocument]

# Adding a format means adding one entry here and one parser module.
PARSERS: dict[DocFormat, Parser] = {
    DocFormat.AUTOSAR_PDF: lambda path, config: parse_autosar_pdf(path, config.asset_dir),
    DocFormat.PDF: lambda path, config: parse_pdf(path),
    DocFormat.DOCX: lambda path, config: parse_docx(path),
    DocFormat.MARKDOWN: lambda path, config: read_markdown(path),
    DocFormat.TEXT: lambda path, config: read_text(path),
}

_WORKSPACE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_PROCESS_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")  # ASPICE ids such as SWE.1


def ingest_document(
    path: Path,
    workspace_id: str,
    process_id: str = "",
    config: IngestionConfig | None = None,
) -> IngestionResult:
    """Raw file in, tagged retrieval-ready chunks out.

    detect -> parse -> canonical Markdown -> chunk by type -> verify -> tag.
    Raises `IngestionError` (with a reason) for anything that cannot be
    ingested faithfully, including content lost between Markdown and chunks;
    nothing is skipped silently.
    """
    config = config or IngestionConfig()
    path = Path(path)
    _validate_ids(workspace_id, process_id)
    fmt = detect_format(path, config)
    parsed = _parse(fmt, path, config)
    markdown = ensure_header(parsed.markdown, parsed.title, content_hash(path.read_bytes()))

    chunks = chunk_markdown(markdown, config.chunking)
    if not chunks:
        raise IngestionError(f"{path.name}: no content chunks were produced")
    warnings = [*parsed.warnings, *_verify_ingest(path, parsed, markdown, chunks)]
    for chunk in chunks:
        chunk.workspace_id, chunk.process_id = workspace_id, process_id
        chunk.source_filename, chunk.source_format = path.name, fmt.value

    return IngestionResult(
        document_id=split_by_structure(markdown)[0].document_id,
        format=fmt,
        source_filename=path.name,
        chunks=chunks,
        counts_by_type=dict(Counter(c.chunk_type for c in chunks)),
        warnings=warnings,
    )


def _validate_ids(workspace_id: str, process_id: str) -> None:
    if not _WORKSPACE_ID_RE.match(workspace_id or ""):
        raise IngestionError(f"invalid workspace_id {workspace_id!r}: use letters, digits, '_' or '-' (max 64)")
    if process_id and not _PROCESS_ID_RE.match(process_id):
        raise IngestionError(f"invalid process_id {process_id!r}: use letters, digits, '_', '-' or '.' (max 64)")


def _parse(fmt: DocFormat, path: Path, config: IngestionConfig) -> ParsedDocument:
    try:
        return PARSERS[fmt](path, config)
    except IngestionError:
        raise
    except Exception as exc:  # a parser bug or an unforeseen file layout
        raise IngestionError(f"{path.name}: parsing as {fmt.value} failed ({type(exc).__name__}: {exc})") from exc


def _verify_ingest(path: Path, parsed: ParsedDocument, markdown: str, chunks: list[Chunk]) -> list[str]:
    """Prove the chunks carry the parsed content; return extra warnings.

    A non-heading Markdown line that no chunk carries fails the ingest. Tables
    the parser wrote but no `table` chunk exists for are reported as a warning.
    """
    missing = verify_coverage(markdown, chunks)
    if missing:
        shown = "; ".join(line[:60] for line in missing[:5])
        raise IngestionError(f"{path.name}: {len(missing)} line(s) lost between parsing and chunking, e.g. {shown}")
    if parsed.table_count and not any(c.chunk_type == "table" for c in chunks):
        return [f"{path.name}: {parsed.table_count} table(s) were parsed but none became a table chunk"]
    return []
