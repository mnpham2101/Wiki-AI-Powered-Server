from pathlib import Path

import pytest
from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks, is_chroma_safe
from ai_service.chunking.code_language import chunk_by_language

SAMPLES = Path(__file__).resolve().parent / "samples"


def load(name: str) -> Document:
    path = SAMPLES / name
    return Document(page_content=path.read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": path.suffix.lstrip(".")})


def test_python_file_splits_at_class_and_def(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_by_language([load("sample_inventory.py")], chunk_size=400)
    print(format_chunks(chunks))

    assert len(chunks) == 3
    assert "class SeedPacket:" in chunks[0].page_content
    assert chunks[1].page_content.startswith("class GreenhouseInventory:")
    assert "def total_grams(self):" in chunks[1].page_content
    assert chunks[2].page_content.startswith("def restock_alert(")
    assert "def price_with_vat(" in chunks[2].page_content
    for c in chunks:
        assert (c.metadata["content_type"], c.metadata["language"], c.metadata["strategy"]) == (
            "code", "python", "code_language")
        assert is_chroma_safe(c.metadata)
    assert "event=chunk.done strategy=code_language input_docs=1 chunks=3" in caplog.text


def test_javascript_file_splits_at_class_and_function():
    chunks = chunk_by_language([load("sample_cart.js")], chunk_size=300)
    print(format_chunks(chunks))
    assert len(chunks) == 4
    assert chunks[1].page_content.startswith("class MoonberryCart {")
    assert chunks[1].page_content.rstrip().endswith("}")
    assert chunks[2].page_content.startswith("function applyMoonberryCoupon(")
    assert "const shippingFee" in chunks[2].page_content
    assert chunks[3].page_content.startswith("function checkoutSummary(")
    assert {c.metadata["language"] for c in chunks} == {"js"}


def test_unknown_language_raises():
    doc = Document(page_content="SELECT 1;", metadata={"source": "query.sql"})
    with pytest.raises(ValueError, match="cannot detect programming language"):
        chunk_by_language([doc])


def test_explicit_language_overrides_file_suffix():
    doc = Document(page_content="def ping():\n    return 'pong'\n", metadata={"source": "snippet.txt"})
    chunks = chunk_by_language([doc], language="python")
    print(format_chunks(chunks))
    assert chunks[0].metadata["language"] == "python"
