"""M1-R08 — recursive chunking at markdown section headings."""
from langchain_core.documents import Document
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from ai_service.chunking.base import log_done, make_chunk
from ai_service.chunking.patterns import HEADING_RE

STRATEGY = "recursive_section"


def chunk_by_section(documents: list[Document], chunk_size: int = 1000,
                     chunk_overlap: int = 0) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter.from_language(
        Language.MARKDOWN, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks = []
    for doc in documents:
        current = ""
        for i, piece in enumerate(splitter.split_text(doc.page_content)):
            starts_with = HEADING_RE.match(piece)
            section = starts_with.group(0) if starts_with else current
            headings = HEADING_RE.findall(piece)
            current = headings[-1] if headings else current
            chunks.append(make_chunk(doc, piece, STRATEGY, i, section=section))
    return log_done(STRATEGY, documents, chunks)
