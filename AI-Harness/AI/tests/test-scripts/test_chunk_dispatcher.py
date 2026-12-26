import pytest
from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks
from ai_service.chunking.dispatcher import STRATEGIES, chunk, chunk_text

CONTRACT_STRATEGIES = {"recursive_paragraph", "recursive_section", "text_image", "table_text",
                       "token", "code_language", "code_mixed", "semantic"}


def test_registry_matches_phase0_contract():
    assert set(STRATEGIES) == CONTRACT_STRATEGIES


def test_chunk_routes_to_the_named_strategy():
    doc = Document(page_content="Intro.\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\nOutro.", metadata={"source": "t.md"})
    chunks = chunk([doc], "table_text")
    print(format_chunks(chunks))
    assert [c.metadata["content_type"] for c in chunks] == ["text", "table", "text"]


def test_chunk_text_wraps_raw_text_with_metadata():
    chunks = chunk_text("def ping():\n    return 1\n", "code_language",
                        metadata={"source": "ping.py"}, chunk_size=200)
    print(format_chunks(chunks))
    assert chunks[0].metadata["source"] == "ping.py"
    assert chunks[0].metadata["language"] == "python"


def test_unknown_strategy_raises():
    with pytest.raises(ValueError, match="unknown strategy 'sentences'"):
        chunk([], "sentences")
