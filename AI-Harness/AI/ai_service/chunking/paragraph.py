"""M1-R08 — recursive chunking at paragraph boundaries ("\n\n" first)."""
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from ai_service.chunking.base import log_done, make_chunk

STRATEGY = "recursive_paragraph"


def chunk_by_paragraph(documents: list[Document], chunk_size: int = 1000,
                       chunk_overlap: int = 200) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks = []
    for doc in documents:
        for i, piece in enumerate(splitter.split_text(doc.page_content)):
            chunks.append(make_chunk(doc, piece, STRATEGY, i))
    return log_done(STRATEGY, documents, chunks)
