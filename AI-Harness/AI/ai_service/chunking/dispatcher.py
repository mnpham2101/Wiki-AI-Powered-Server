"""One entry point: chunk(documents, strategy, **params)."""
from langchain_core.documents import Document

from ai_service.chunking.code_language import chunk_by_language
from ai_service.chunking.code_mixed import chunk_code_and_text
from ai_service.chunking.paragraph import chunk_by_paragraph
from ai_service.chunking.section import chunk_by_section
from ai_service.chunking.semantic import chunk_semantic
from ai_service.chunking.table_text import chunk_tables_and_text
from ai_service.chunking.text_image import chunk_text_and_images
from ai_service.chunking.tokens import chunk_by_tokens

STRATEGIES = {
    "recursive_paragraph": chunk_by_paragraph,
    "recursive_section": chunk_by_section,
    "text_image": chunk_text_and_images,
    "table_text": chunk_tables_and_text,
    "token": chunk_by_tokens,
    "code_language": chunk_by_language,
    "code_mixed": chunk_code_and_text,
    "semantic": chunk_semantic,
}


def chunk(documents: list[Document], strategy: str, **params) -> list[Document]:
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}; choose one of {sorted(STRATEGIES)}")
    return STRATEGIES[strategy](documents, **params)


def chunk_text(text: str, strategy: str, metadata: dict | None = None, **params) -> list[Document]:
    return chunk([Document(page_content=text, metadata=dict(metadata or {}))], strategy, **params)
