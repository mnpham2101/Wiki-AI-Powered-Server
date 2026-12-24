"""Shared errors, metadata and logging for document parsers."""

import json
import logging
from pathlib import Path

from langchain_core.documents import Document


log = logging.getLogger("ai.parsers")


class ParseError(Exception):
    """The input could not be read or parsed."""


class UnsupportedFormatError(ParseError):
    """No parser is registered for the input format."""


class FetchError(ParseError):
    """A web page could not be downloaded."""


def require_file(path: str | Path) -> Path:
    file_path = Path(path)
    if not file_path.is_file():
        raise ParseError(f"file not found: {file_path}")
    return file_path


def base_metadata(source: str, file_type: str, page: int = 0) -> dict[str, str | int]:
    return {"source": source, "file_type": file_type, "page": page}


def to_json(values: list) -> str:
    """Store list metadata as a JSON string for the vector store."""
    return json.dumps(values, ensure_ascii=False)


def log_parse_done(docs: list[Document], source: str, file_type: str) -> list[Document]:
    chars = sum(len(doc.page_content) for doc in docs)
    log.info(
        "event=parse.done source=%s file_type=%s documents=%d chars=%d",
        source,
        file_type,
        len(docs),
        chars,
    )
    if chars == 0:
        log.warning("event=parse.empty source=%s file_type=%s", source, file_type)
    return docs
