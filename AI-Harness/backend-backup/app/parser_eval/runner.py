"""Subtask 4: ingest a file, read it with the oracle, score the difference."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.ingestion import IngestionError, ingest_document

from .metrics import EvalConfig, FileVerdict, TableScore, TextScore, judge, table_integrity, text_recall
from .oracle import expected_content

REAL_DOCUMENT_CONFIG = EvalConfig(min_text_recall=0.97, min_cell_recall=0.97)


@dataclass
class FileResult:
    name: str
    format: str = ""
    verdict: FileVerdict = field(default_factory=lambda: FileVerdict(False))
    text: TextScore | None = None
    tables: TableScore | None = None
    allowed_drops: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skipped: str = ""  # reason the file was not evaluated (for example, not available)
    trap: str = ""


def evaluate_file(path: Path, config: EvalConfig | None = None, trap: str = "") -> FileResult:
    path = Path(path)
    if not path.exists():
        return FileResult(name=path.name, skipped="not available", trap=trap)
    expected = expected_content(path)
    try:
        ingested = ingest_document(path, "eval")
    except IngestionError as exc:  # a refused file is a failed result, not a crash
        return FileResult(name=path.name, verdict=FileVerdict(False, [f"ingest failed: {exc}"]),
                          allowed_drops=expected.allowed_drops, trap=trap)
    text = text_recall(expected, ingested.chunks)
    tables = table_integrity(expected, ingested.chunks)
    return FileResult(name=path.name, format=ingested.format.value, verdict=judge(text, tables, config),
                      text=text, tables=tables, allowed_drops=expected.allowed_drops,
                      warnings=ingested.warnings, trap=trap)


def evaluate_corpus(paths: list[Path], config: EvalConfig | None = None) -> list[FileResult]:
    return [evaluate_file(p, config) for p in paths]
