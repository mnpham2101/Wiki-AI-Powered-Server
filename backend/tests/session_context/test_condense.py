from __future__ import annotations

import pytest

from app.session_context.condense import (
    MAX_SUMMARY_CHARS,
    SessionSource,
    SessionTurn,
    build_session_chunks,
    build_summary_chunk,
    extract_reference_chunks,
)
from app.session_context.models import SessionContextError


def test_build_summary_chunk_joins_question_and_answer_in_order():
    turns = [
        SessionTurn("What is SWE.2?", "Software architectural design."),
        SessionTurn("And SWE.6?", "Software qualification test."),
    ]
    chunk = build_summary_chunk(turns)
    assert chunk.chunk_type == "summary"
    first, second = chunk.text.split("\n\n")
    assert first.startswith("Q: What is SWE.2?") and "architectural design" in first
    assert second.startswith("Q: And SWE.6?")


def test_build_summary_chunk_strips_code_and_images_from_turns():
    turns = [SessionTurn("Show the code", "```x = 1```\nHere is the answer ![d](d.png)")]
    chunk = build_summary_chunk(turns)
    assert "```" not in chunk.text and "![" not in chunk.text
    assert "Here is the answer" in chunk.text


def test_build_summary_chunk_raises_on_no_turns():
    with pytest.raises(SessionContextError):
        build_summary_chunk([])


def test_build_summary_chunk_caps_at_max_chars():
    long_answer = "word " * 1000
    chunk = build_summary_chunk([SessionTurn("q", long_answer)])
    assert len(chunk.text) <= MAX_SUMMARY_CHARS
    assert chunk.text.endswith("…")


def test_extract_reference_chunks_finds_autosar_url_in_text():
    turns = [SessionTurn("See https://www.autosar.org/standards/foo", "ok")]
    refs = extract_reference_chunks(turns)
    assert [r.text for r in refs] == ["https://www.autosar.org/standards/foo"]
    assert all(r.chunk_type == "reference" for r in refs)


def test_extract_reference_chunks_builds_local_citation_from_source():
    source = SessionSource(source_filename="SWE2_spec.pdf", heading_path="3.1 Interfaces")
    refs = extract_reference_chunks([SessionTurn("q", "a", (source,))])
    assert refs[0].text == "SWE2_spec.pdf > 3.1 Interfaces"


def test_extract_reference_chunks_deduplicates_in_first_seen_order():
    source = SessionSource(source_filename="spec.pdf")
    turns = [
        SessionTurn("q1", "see https://www.autosar.org/x", (source,)),
        SessionTurn("q2", "see https://www.autosar.org/x again", (source,)),
    ]
    refs = [c.text for c in extract_reference_chunks(turns)]
    assert refs == ["https://www.autosar.org/x", "spec.pdf"]


def test_extract_reference_chunks_empty_when_nothing_cited():
    assert extract_reference_chunks([SessionTurn("q", "a")]) == []


def test_build_session_chunks_puts_summary_first_then_references():
    source = SessionSource(source_filename="spec.pdf")
    turns = [SessionTurn("q", "a", (source,))]
    chunks = build_session_chunks(turns)
    assert chunks[0].chunk_type == "summary"
    assert [c.chunk_type for c in chunks[1:]] == ["reference"]
