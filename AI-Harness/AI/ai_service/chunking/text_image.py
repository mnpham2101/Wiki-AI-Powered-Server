"""M1-R09 — image references and inline SVG become image chunks; prose becomes text chunks."""
from langchain_core.documents import Document

from ai_service.chunking.base import log_done, make_chunk, split_plain_text, split_segments
from ai_service.chunking.patterns import IMAGE_RE, SVG_TITLE_RE

STRATEGY = "text_image"


def image_fields(match) -> dict:
    if match.group("svg"):
        title = SVG_TITLE_RE.search(match.group("svg"))
        return {"image_src": "inline-svg", "image_alt": title.group(1).strip() if title else ""}
    return {"image_src": match.group("src"), "image_alt": match.group("alt")}


def chunk_text_and_images(documents: list[Document], chunk_size: int = 1000,
                          chunk_overlap: int = 200) -> list[Document]:
    chunks = []
    for doc in documents:
        pieces = []
        for kind, content, match in split_segments(doc.page_content, IMAGE_RE):
            if kind == "match":
                pieces.append((content.strip(), "image", image_fields(match)))
            else:
                pieces += [(t, "text", {}) for t in split_plain_text(content, chunk_size, chunk_overlap)]
        for i, (content, content_type, extra) in enumerate(pieces):
            chunks.append(make_chunk(doc, content, STRATEGY, i, content_type=content_type, **extra))
    return log_done(STRATEGY, documents, chunks)
