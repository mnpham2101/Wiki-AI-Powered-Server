"""M1-R10 — each markdown pipe table or HTML <table> becomes one table chunk."""
import json

from langchain_core.documents import Document

from ai_service.chunking.base import log_done, make_chunk, split_plain_text, split_segments
from ai_service.chunking.patterns import HTML_CELL_RE, TABLE_RE

STRATEGY = "table_text"


def table_fields(match) -> dict:
    if match.group("pipe"):
        lines = match.group("pipe").strip().splitlines()
        columns = [c.strip() for c in lines[0].strip().strip("|").split("|")]
        return {"table_format": "pipe", "table_columns": json.dumps(columns), "table_rows": len(lines) - 2}
    html = match.group("html")
    columns = [c.strip() for c in HTML_CELL_RE.findall(html)]
    rows = html.lower().count("<tr") - (1 if columns else 0)
    return {"table_format": "html", "table_columns": json.dumps(columns), "table_rows": rows}


def chunk_tables_and_text(documents: list[Document], chunk_size: int = 1000,
                          chunk_overlap: int = 200) -> list[Document]:
    chunks = []
    for doc in documents:
        pieces = []
        for kind, content, match in split_segments(doc.page_content, TABLE_RE):
            if kind == "match":
                pieces.append((content.strip(), "table", table_fields(match)))
            else:
                pieces += [(t, "text", {}) for t in split_plain_text(content, chunk_size, chunk_overlap)]
        for i, (content, content_type, extra) in enumerate(pieces):
            chunks.append(make_chunk(doc, content, STRATEGY, i, content_type=content_type, **extra))
    return log_done(STRATEGY, documents, chunks)
