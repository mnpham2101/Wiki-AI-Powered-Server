"""M1-R13 — semantic chunking: split where sentence embeddings change sharply."""
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_experimental.text_splitter import SemanticChunker

from ai_service.chunking.base import log_done, make_chunk
from ai_service.llm.client import get_embeddings

STRATEGY = "semantic"


def chunk_semantic(documents: list[Document], embeddings: Embeddings | None = None,
                   buffer_size: int = 1, breakpoint_threshold_type: str = "percentile",
                   breakpoint_threshold_amount: float | None = None) -> list[Document]:
    splitter = SemanticChunker(
        embeddings if embeddings is not None else get_embeddings(),
        buffer_size=buffer_size,
        breakpoint_threshold_type=breakpoint_threshold_type,
        breakpoint_threshold_amount=breakpoint_threshold_amount,
    )
    chunks = []
    for doc in documents:
        for i, piece in enumerate(splitter.split_text(doc.page_content.strip())):
            chunks.append(make_chunk(doc, piece, STRATEGY, i))
    return log_done(STRATEGY, documents, chunks)
