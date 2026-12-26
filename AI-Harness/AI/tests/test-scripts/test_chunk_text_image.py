from pathlib import Path

from langchain_core.documents import Document

from ai_service.chunking.base import format_chunks, is_chroma_safe
from ai_service.chunking.text_image import chunk_text_and_images

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_images_and_text_become_separate_chunks(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_text_and_images([load("images_observatory.md")], chunk_size=300, chunk_overlap=0)
    print(format_chunks(chunks))

    assert [c.metadata["content_type"] for c in chunks] == [
        "text", "image", "text", "image", "text", "image", "text"]
    images = [c for c in chunks if c.metadata["content_type"] == "image"]
    assert [(c.metadata["image_src"], c.metadata["image_alt"]) for c in images] == [
        ("observatory-dome.svg", "Cross-section of the Halvard dome"),
        ("images/halvard-mount.png", "Telescope mount photo"),
        ("inline-svg", "Star chart of the Kestrel Ridge horizon"),
    ]
    assert (ASSETS / images[0].metadata["image_src"]).exists()
    assert images[2].page_content.startswith("<svg") and images[2].page_content.endswith("</svg>")
    for c in chunks:
        assert c.metadata["strategy"] == "text_image"
        assert is_chroma_safe(c.metadata)
        if c.metadata["content_type"] == "text":
            assert "![" not in c.page_content and "<svg" not in c.page_content
    assert "14 crowns" in chunks[-1].page_content
    assert "event=chunk.done strategy=text_image input_docs=1 chunks=7" in caplog.text


def test_document_without_images_gives_only_text_chunks():
    doc = Document(page_content="Plain prose only.\n\nNo pictures here.", metadata={"source": "plain.md"})
    chunks = chunk_text_and_images([doc])
    print(format_chunks(chunks))
    assert [c.metadata["content_type"] for c in chunks] == ["text"]
