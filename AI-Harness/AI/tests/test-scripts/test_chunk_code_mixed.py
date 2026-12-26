from pathlib import Path

from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks, is_chroma_safe
from ai_service.chunking.code_mixed import chunk_code_and_text

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_code_images_and_text_are_separated(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_code_and_text([load("code_lockers_guide.md")], chunk_size=300, chunk_overlap=0)
    print(format_chunks(chunks))

    assert [c.metadata["content_type"] for c in chunks] == [
        "text", "image", "text", "code", "text", "code", "text"]
    assert chunks[1].metadata["image_src"] == "images/locker-wall.png"
    assert chunks[3].metadata["language"] == "python"
    assert chunks[3].page_content.startswith("def reserve_locker(wall, parcel_size):")
    assert chunks[5].metadata["language"] == "js"
    assert chunks[5].page_content.startswith("function formatPickupCode(")
    for c in chunks:
        assert "```" not in c.page_content
        assert c.metadata["strategy"] == "code_mixed"
        assert is_chroma_safe(c.metadata)
    assert "event=chunk.done strategy=code_mixed input_docs=1 chunks=7" in caplog.text


def test_image_syntax_inside_a_fence_stays_code():
    text = "Intro.\n\n```markdown\n![not an image](x.png)\n```\n\nOutro."
    chunks = chunk_code_and_text([Document(page_content=text, metadata={"source": "m.md"})])
    print(format_chunks(chunks))
    assert [c.metadata["content_type"] for c in chunks] == ["text", "code", "text"]
    assert chunks[1].metadata["language"] == "markdown"


def test_unknown_fence_language_is_kept_as_tag():
    text = "```sql\nSELECT name FROM lockers;\n```"
    chunks = chunk_code_and_text([Document(page_content=text, metadata={"source": "q.md"})])
    print(format_chunks(chunks))
    assert (chunks[0].metadata["content_type"], chunks[0].metadata["language"]) == ("code", "sql")
