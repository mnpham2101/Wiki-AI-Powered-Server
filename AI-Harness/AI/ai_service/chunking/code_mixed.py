"""M1-R12 — fenced code, images and prose of one markdown document chunked separately."""
import re

from langchain_core.documents import Document

from ai_service.chunking.base import log_done, make_chunk, split_plain_text, split_segments
from ai_service.chunking.code_language import resolve_language, split_code
from ai_service.chunking.patterns import FENCE_RE, IMAGE_RE
from ai_service.chunking.text_image import image_fields

STRATEGY = "code_mixed"
# Fences come first so an image reference written inside a code block stays code.
MIXED_RE = re.compile(f"{FENCE_RE.pattern}|{IMAGE_RE.pattern}", re.M | re.S | re.I)


def chunk_code_and_text(documents: list[Document], chunk_size: int = 1000, chunk_overlap: int = 200,
                        code_chunk_size: int = 400) -> list[Document]:
    chunks = []
    for doc in documents:
        pieces = []
        for kind, content, match in split_segments(doc.page_content, MIXED_RE):
            if kind == "text":
                pieces += [(t, "text", {}) for t in split_plain_text(content, chunk_size, chunk_overlap)]
            elif match.group("code") is not None:
                tag = match.group("lang")
                lang = resolve_language(tag)
                name = lang.value if lang else tag.lower()
                for code in split_code(match.group("code").strip("\n"), lang, code_chunk_size, 0):
                    pieces.append((code, "code", {"language": name}))
            else:
                pieces.append((content.strip(), "image", image_fields(match)))
        for i, (content, content_type, extra) in enumerate(pieces):
            chunks.append(make_chunk(doc, content, STRATEGY, i, content_type=content_type, **extra))
    return log_done(STRATEGY, documents, chunks)
