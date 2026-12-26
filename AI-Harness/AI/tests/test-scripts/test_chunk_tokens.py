from pathlib import Path

import pytest
import tiktoken
from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks, is_chroma_safe
from ai_service.chunking.dispatcher import chunk_text
from ai_service.chunking.tokens import TOKENIZER_MODEL, chunk_by_tokens

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_token_chunks_have_fixed_token_size_and_overlap(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_by_tokens([load("prose_lighthouse.md")], chunk_size=100, chunk_overlap=20)
    print(format_chunks(chunks))

    assert len(chunks) == 7
    assert [c.metadata["token_count"] for c in chunks] == [100, 100, 100, 100, 100, 100, 38]
    encoding = tiktoken.encoding_for_model(TOKENIZER_MODEL)
    for first, second in zip(chunks, chunks[1:]):
        assert encoding.encode(first.page_content)[-20:] == encoding.encode(second.page_content)[:20]
    for c in chunks:
        assert c.metadata["strategy"] == "token"
        assert is_chroma_safe(c.metadata)
    assert "event=chunk.done strategy=token input_docs=1 chunks=7" in caplog.text


def test_token_chunks_with_cl100k_base_encoding():
    chunks = chunk_by_tokens([load("prose_lighthouse.md")], chunk_size=100, chunk_overlap=20,
                             encoding_name="cl100k_base")
    print(format_chunks(chunks))
    counts = [c.metadata["token_count"] for c in chunks]
    print("cl100k chunks:", len(chunks), counts)

    assert len(chunks) == 7
    assert counts == [100, 100, 100, 100, 100, 100, 36]
    encoding = tiktoken.get_encoding("cl100k_base")
    for first, second in zip(chunks, chunks[1:]):
        assert encoding.encode(first.page_content)[-20:] == encoding.encode(second.page_content)[:20]
    for c in chunks:
        assert c.metadata["strategy"] == "token"
        assert is_chroma_safe(c.metadata)


def test_token_chunks_invalid_encoding_name_raises():
    with pytest.raises(ValueError):
        chunk_by_tokens([load("prose_lighthouse.md")], encoding_name="no_such_encoding")


def test_dispatcher_passes_encoding_name():
    chunks = chunk_text(load("prose_lighthouse.md").page_content, "token", chunk_size=100,
                        encoding_name="cl100k_base")
    print(len(chunks))
    assert chunks
