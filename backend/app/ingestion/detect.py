"""Subtask 1: choose the parser for a file from its content, not its name alone."""
from __future__ import annotations

import zipfile
from pathlib import Path

import pymupdf

from .models import DocFormat, IngestionConfig, IngestionError

_PDF_MAGIC = b"%PDF-"
_ZIP_MAGIC = b"PK\x03\x04"
_TEXT_EXTENSIONS = {".md": DocFormat.MARKDOWN, ".markdown": DocFormat.MARKDOWN, ".txt": DocFormat.TEXT}
_AUTOSAR_COVER_LABEL = "Document Identification No"


def detect_format(path: Path, config: IngestionConfig | None = None) -> DocFormat:
    """Return the `DocFormat` of `path`, or raise `IngestionError` saying why not.

    Binary formats are recognised by their first bytes, so a renamed file is
    parsed as what it really is. A PDF is then probed for the AUTOSAR cover
    page (`Document Identification No`) to pick the specialised parser.
    """
    config = config or IngestionConfig()
    path = Path(path)
    _check_file(path, config)
    ext = path.suffix.lower()
    magic = _read_head(path)

    if magic.startswith(_PDF_MAGIC):
        return DocFormat.AUTOSAR_PDF if _looks_like_autosar_cover(path) else DocFormat.PDF
    if magic.startswith(_ZIP_MAGIC):
        if _is_docx(path):
            return DocFormat.DOCX
        raise IngestionError(f"{path.name}: a zip archive, not a Word (.docx) document")
    if ext in (".pdf", ".docx"):
        raise IngestionError(f"{path.name}: extension {ext} but the content is not a valid {ext[1:].upper()} file")
    if ext in _TEXT_EXTENSIONS:
        if b"\x00" in _read_head(path, 8192):
            raise IngestionError(f"{path.name}: binary content in a {ext} file")
        return _TEXT_EXTENSIONS[ext]
    raise IngestionError(f"{path.name}: unsupported format '{ext or 'no extension'}' (supported: .pdf .docx .md .txt)")


def _check_file(path: Path, config: IngestionConfig) -> None:
    if not path.is_file():
        raise IngestionError(f"{path}: file not found")
    size = path.stat().st_size
    if size == 0:
        raise IngestionError(f"{path.name}: file is empty")
    if size > config.max_file_bytes:
        raise IngestionError(f"{path.name}: {size} bytes exceeds the {config.max_file_bytes} byte limit")


def _read_head(path: Path, count: int = 8) -> bytes:
    with path.open("rb") as handle:
        return handle.read(count)


def _is_docx(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as archive:
            return "word/document.xml" in archive.namelist()
    except zipfile.BadZipFile:
        return False


def _looks_like_autosar_cover(path: Path) -> bool:
    try:
        with pymupdf.open(path) as doc:
            if doc.needs_pass:
                raise IngestionError(f"{path.name}: the PDF is password-protected")
            return doc.page_count > 0 and _AUTOSAR_COVER_LABEL in doc[0].get_text()
    except IngestionError:
        raise
    except Exception as exc:  # pymupdf raises several types for damaged files
        raise IngestionError(f"{path.name}: cannot read the PDF ({exc})") from exc
