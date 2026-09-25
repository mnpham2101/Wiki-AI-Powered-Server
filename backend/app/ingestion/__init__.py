"""Multi-modal ingestion pipeline (TASK-202).

Public API — one entry per subtask in ../../task_202_breakdown.md:
    detect_format, read_markdown / read_text, parse_docx, parse_pdf,
    parse_autosar_pdf, ingest_document.
"""
from .detect import detect_format
from .models import DocFormat, IngestionConfig, IngestionError, IngestionResult, ParsedDocument

__all__ = [
    "DocFormat", "IngestionConfig", "IngestionError", "IngestionResult", "ParsedDocument",
    "detect_format",
]
