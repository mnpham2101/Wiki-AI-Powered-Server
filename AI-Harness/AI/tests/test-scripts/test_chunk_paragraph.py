from pathlib import Path

from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks, is_chroma_safe
from ai_service.chunking.paragraph import chunk_by_paragraph

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_paragraph_chunks_keep_every_paragraph_whole(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    doc = load("sections_handbook.md")
    chunks = chunk_by_paragraph([doc], chunk_size=200, chunk_overlap=0)
    print(format_chunks(chunks))

    assert len(chunks) == 9
    paragraphs = [p.strip() for p in doc.page_content.split("\n\n") if p.strip() and not p.startswith("#")]
    for paragraph in paragraphs:
        assert sum(paragraph in c.page_content for c in chunks) == 1, paragraph
    assert chunks[1].page_content.startswith("## Membership Fees\n\nAdult members pay 48 tidecoins")
    assert chunks[2].page_content.startswith("A member who pays late")
    assert [c.metadata["chunk_index"] for c in chunks] == list(range(9))
    for c in chunks:
        assert c.metadata["strategy"] == "recursive_paragraph"
        assert c.metadata["content_type"] == "text"
        assert c.metadata["source"] == "sections_handbook.md"
        assert len(c.page_content) <= 200
        assert is_chroma_safe(c.metadata)
    assert "event=chunk.done strategy=recursive_paragraph input_docs=1 chunks=9" in caplog.text


def test_chunk_index_restarts_for_each_document():
    a = Document(page_content="Alpha one.\n\nAlpha two.", metadata={"source": "a.md"})
    b = Document(page_content="Beta one.", metadata={"source": "b.md"})
    chunks = chunk_by_paragraph([a, b], chunk_size=12, chunk_overlap=0)
    print(format_chunks(chunks))
    assert [(c.metadata["source"], c.metadata["chunk_index"]) for c in chunks] == [
        ("a.md", 0), ("a.md", 1), ("b.md", 0)]
