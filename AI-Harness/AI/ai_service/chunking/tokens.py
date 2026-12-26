"""M1-R11 — chunking by tokens with TokenTextSplitter (tiktoken tokenizer)."""
import tiktoken
from langchain_core.documents import Document
from langchain_text_splitters import TokenTextSplitter

from ai_service.chunking.base import log_done, make_chunk

STRATEGY = "token"
TOKENIZER_MODEL = "gpt2"   # TokenTextSplitter's default tiktoken encoding


def chunk_by_tokens(documents: list[Document], chunk_size: int = 100,
                    chunk_overlap: int = 20, encoding_name: str | None = None) -> list[Document]:
    if encoding_name is None:
        splitter = TokenTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        encoding = tiktoken.encoding_for_model(TOKENIZER_MODEL)
    else:
        splitter = TokenTextSplitter(encoding_name=encoding_name, chunk_size=chunk_size,
                                     chunk_overlap=chunk_overlap)
        encoding = tiktoken.get_encoding(encoding_name)
    chunks = []
    for doc in documents:
        for i, piece in enumerate(splitter.split_text(doc.page_content)):
            chunks.append(make_chunk(doc, piece, STRATEGY, i, token_count=len(encoding.encode(piece))))
    return log_done(STRATEGY, documents, chunks)
