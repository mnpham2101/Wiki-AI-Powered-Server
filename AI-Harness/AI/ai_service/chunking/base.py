"""Helpers shared by every chunking strategy (Phase 0 §3.7 chunk metadata)."""
import json
import logging

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

log = logging.getLogger("ai.chunking")


def make_chunk(parent: Document, content: str, strategy: str, chunk_index: int,
               content_type: str = "text", section: str = "", language: str = "",
               **extra) -> Document:
    metadata = dict(parent.metadata)
    metadata.update(content_type=content_type, strategy=strategy, chunk_index=chunk_index,
                    section=section, language=language, **extra)
    return Document(page_content=content, metadata=metadata)


def split_plain_text(text: str, chunk_size: int = 1000, chunk_overlap: int = 200) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return splitter.split_text(text)


def split_segments(text: str, pattern) -> list[tuple[str, str, object]]:
    """Cut text into ("text", str, None) and ("match", str, re.Match) pieces in document order."""
    segments, pos = [], 0
    for match in pattern.finditer(text):
        if text[pos:match.start()].strip():
            segments.append(("text", text[pos:match.start()], None))
        segments.append(("match", match.group(0), match))
        pos = match.end()
    if text[pos:].strip():
        segments.append(("text", text[pos:], None))
    return segments


def log_done(strategy: str, documents: list[Document], chunks: list[Document]) -> list[Document]:
    log.info("event=chunk.done strategy=%s input_docs=%d chunks=%d",
             strategy, len(documents), len(chunks))
    return chunks


def is_chroma_safe(metadata: dict) -> bool:
    return all(isinstance(v, (str, int, float, bool)) for v in metadata.values())


def format_chunks(chunks: list[Document]) -> str:
    lines = []
    for c in chunks:
        m = c.metadata
        lines.append(f"--- chunk {m['chunk_index']} | {m['content_type']} | {len(c.page_content)} chars")
        lines.append(c.page_content)
        lines.append("metadata: " + json.dumps(m, ensure_ascii=False, sort_keys=True))
    return "\n".join(lines)
