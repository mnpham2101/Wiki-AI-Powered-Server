"""Types shared by the ingestion subtasks (TASK-202)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from app.chunking import Chunk, ChunkConfig


class IngestionError(Exception):
    """The file cannot be ingested faithfully. Never swallowed: the caller
    (upload API, CLI) shows the reason to the user."""


class DocFormat(str, Enum):
    AUTOSAR_PDF = "autosar_pdf"
    PDF = "pdf"
    DOCX = "docx"
    MARKDOWN = "markdown"
    TEXT = "text"


@dataclass
class IngestionConfig:
    max_file_bytes: int = 50 * 1024 * 1024  # larger uploads are refused
    chunking: ChunkConfig = field(default_factory=ChunkConfig)
    asset_dir: Path | None = None  # where AUTOSAR diagram SVGs are exported; None = not exported


@dataclass
class ParsedDocument:
    """What every parser returns: canonical Markdown plus facts about it."""
    markdown: str
    format: DocFormat
    title: str
    table_count: int = 0  # pipe tables the parser wrote
    warnings: list[str] = field(default_factory=list)


@dataclass
class IngestionResult:
    document_id: str
    format: DocFormat
    source_filename: str
    chunks: list[Chunk]
    counts_by_type: dict[str, int]
    warnings: list[str] = field(default_factory=list)
