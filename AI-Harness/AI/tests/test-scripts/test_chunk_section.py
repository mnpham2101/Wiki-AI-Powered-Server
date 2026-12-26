from pathlib import Path

from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks, is_chroma_safe
from ai_service.chunking.section import chunk_by_section

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"
HEADINGS = ["# Lumen Bay Ferry Cooperative Handbook", "## Membership Fees", "## Boarding Rules",
            "## Lost Property", "## Storm Cancellations"]


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_one_chunk_per_section(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_by_section([load("sections_handbook.md")], chunk_size=400)
    print(format_chunks(chunks))

    assert len(chunks) == 5
    assert [c.metadata["section"] for c in chunks] == HEADINGS
    for c in chunks:
        assert c.page_content.startswith(c.metadata["section"])
        assert c.metadata["strategy"] == "recursive_section"
        assert is_chroma_safe(c.metadata)
    assert "48 tidecoins" in chunks[1].page_content
    assert "7 minutes" in chunks[2].page_content
    assert "event=chunk.done strategy=recursive_section input_docs=1 chunks=5" in caplog.text


def test_long_section_is_split_and_keeps_its_heading_in_metadata():
    chunks = chunk_by_section([load("sections_handbook.md")], chunk_size=200)
    print(format_chunks(chunks))
    assert len(chunks) == 9
    assert [c.metadata["section"] for c in chunks] == [HEADINGS[0]] + [h for h in HEADINGS[1:] for _ in (1, 2)]
    assert chunks[2].page_content.startswith("A member who pays late")
    assert chunks[2].metadata["section"] == "## Membership Fees"


def test_small_sections_merge_when_chunk_size_allows():
    chunks = chunk_by_section([load("sections_handbook.md")], chunk_size=600)
    print(format_chunks(chunks))
    assert len(chunks) == 4
    assert chunks[0].metadata["section"] == HEADINGS[0]
    assert "## Membership Fees" in chunks[0].page_content
