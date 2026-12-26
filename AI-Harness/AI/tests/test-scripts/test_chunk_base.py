import re

from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks, is_chroma_safe, log_done, make_chunk, split_segments


def test_make_chunk_adds_contract_keys_and_keeps_parent_metadata():
    parent = Document(page_content="x", metadata={"source": "a.md", "file_type": "md"})
    chunk = make_chunk(parent, "hello", "recursive_paragraph", 3)
    print(format_chunks([chunk]))
    assert chunk.metadata == {"source": "a.md", "file_type": "md", "content_type": "text",
                              "strategy": "recursive_paragraph", "chunk_index": 3,
                              "section": "", "language": ""}
    assert parent.metadata == {"source": "a.md", "file_type": "md"}


def test_is_chroma_safe_rejects_none_and_lists():
    assert is_chroma_safe({"a": "x", "b": 1, "c": 0.5, "d": True})
    assert not is_chroma_safe({"a": None})
    assert not is_chroma_safe({"a": ["x"]})


def test_split_segments_keeps_order_and_drops_blank_text():
    segments = split_segments("intro\n[X]\n\n[Y]\noutro", re.compile(r"\[\w\]"))
    print([(kind, text) for kind, text, _ in segments])
    assert [(kind, text) for kind, text, _ in segments] == [
        ("text", "intro\n"), ("match", "[X]"), ("match", "[Y]"), ("text", "\noutro")]


def test_log_done_writes_event_line(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    log_done("token", [Document(page_content="a")], [])
    assert "event=chunk.done strategy=token input_docs=1 chunks=0" in caplog.text
