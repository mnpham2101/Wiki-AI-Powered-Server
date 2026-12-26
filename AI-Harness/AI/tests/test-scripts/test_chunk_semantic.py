import os
from pathlib import Path

import pytest
from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks, is_chroma_safe
from ai_service.chunking.semantic import chunk_semantic
from ai_service.llm.fakes import FakeEmbeddings

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_semantic_chunks_follow_topic_changes(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_semantic([load("semantic_topics.md")], embeddings=FakeEmbeddings(),
                            buffer_size=0, breakpoint_threshold_amount=90)
    print(format_chunks(chunks))

    assert len(chunks) == 3
    topics = ["coffee", "volcano", "tax"]
    for chunk, topic in zip(chunks, topics):
        words = chunk.page_content.lower()
        assert topic in words
        assert all(other not in words for other in topics if other != topic)
        assert chunk.metadata["strategy"] == "semantic"
        assert is_chroma_safe(chunk.metadata)
    assert "event=chunk.done strategy=semantic input_docs=1 chunks=3" in caplog.text


def test_default_settings_blur_the_boundary_with_fake_embeddings():
    chunks = chunk_semantic([load("semantic_topics.md")], embeddings=FakeEmbeddings())
    print(format_chunks(chunks))
    assert len(chunks) == 2


@pytest.mark.live
@pytest.mark.skipif(not (os.getenv("LLM_BASE_URL") and os.getenv("EMBEDDING_API_KEY")),
                    reason="LLM_BASE_URL or EMBEDDING_API_KEY not set")
def test_semantic_with_real_embeddings():
    chunks = chunk_semantic([load("semantic_topics.md")], buffer_size=0, breakpoint_threshold_amount=90)
    print(format_chunks(chunks))
    assert 2 <= len(chunks) <= 4
    assert chunks[0].page_content.startswith("Coffee beans")
