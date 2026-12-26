import json
from pathlib import Path

from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks, is_chroma_safe
from ai_service.chunking.table_text import chunk_tables_and_text

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_each_pipe_table_is_one_chunk(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_tables_and_text([load("tables_workshop.md")], chunk_size=300, chunk_overlap=0)
    print(format_chunks(chunks))

    assert [c.metadata["content_type"] for c in chunks] == ["text", "table", "text", "table", "text"]
    services, parts = chunks[1], chunks[3]
    assert json.loads(services.metadata["table_columns"]) == ["Service", "Price (EUR)", "Duration"]
    assert services.metadata["table_rows"] == 3
    assert "| Full winter service | 89 | 2 days |" in services.page_content
    assert json.loads(parts.metadata["table_columns"]) == ["Part", "Brand", "In stock"]
    assert "| Inner tube 28 inch | Pellow | 0 |" in parts.page_content
    for c in chunks:
        assert is_chroma_safe(c.metadata)
        if c.metadata["content_type"] == "text":
            assert "|---" not in c.page_content
    assert "event=chunk.done strategy=table_text input_docs=1 chunks=5" in caplog.text


def test_html_table_is_one_chunk():
    html = ("Opening hours below.\n\n<table><tr><th>Day</th><th>Hours</th></tr>"
            "<tr><td>Mon</td><td>9-17</td></tr><tr><td>Sat</td><td>10-14</td></tr></table>\n\n"
            "Closed on Sundays.")
    chunks = chunk_tables_and_text([Document(page_content=html, metadata={"source": "hours.html"})])
    print(format_chunks(chunks))
    assert [c.metadata["content_type"] for c in chunks] == ["text", "table", "text"]
    assert chunks[1].metadata["table_format"] == "html"
    assert json.loads(chunks[1].metadata["table_columns"]) == ["Day", "Hours"]
    assert chunks[1].metadata["table_rows"] == 2
