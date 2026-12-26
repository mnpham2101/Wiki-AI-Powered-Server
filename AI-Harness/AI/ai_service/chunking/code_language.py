"""M1-R12 — source code split with RecursiveCharacterTextSplitter.from_language()."""
from pathlib import PurePath

from langchain_core.documents import Document
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from ai_service.chunking.base import log_done, make_chunk, split_plain_text

STRATEGY = "code_language"

ALIASES = {
    "python": Language.PYTHON, "py": Language.PYTHON,
    "javascript": Language.JS, "js": Language.JS, "jsx": Language.JS,
    "typescript": Language.TS, "ts": Language.TS,
    "java": Language.JAVA, "go": Language.GO, "rust": Language.RUST, "rs": Language.RUST,
    "cpp": Language.CPP, "c++": Language.CPP, "csharp": Language.CSHARP, "cs": Language.CSHARP,
    "c#": Language.CSHARP, "php": Language.PHP, "ruby": Language.RUBY, "rb": Language.RUBY,
    "html": Language.HTML, "markdown": Language.MARKDOWN, "md": Language.MARKDOWN,
}


def resolve_language(name: str | None) -> Language | None:
    return ALIASES.get((name or "").strip().lower())


def language_from_source(source: str) -> Language | None:
    return resolve_language(PurePath(source).suffix.lstrip("."))


def split_code(code: str, language: Language | None, chunk_size: int, chunk_overlap: int) -> list[str]:
    if language is None:
        return split_plain_text(code, chunk_size, chunk_overlap)
    splitter = RecursiveCharacterTextSplitter.from_language(
        language, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return splitter.split_text(code)


def chunk_by_language(documents: list[Document], language: str | None = None,
                      chunk_size: int = 400, chunk_overlap: int = 0) -> list[Document]:
    chunks = []
    for doc in documents:
        source = str(doc.metadata.get("source", ""))
        lang = resolve_language(language) if language else language_from_source(source)
        if lang is None:
            raise ValueError(f"cannot detect programming language of {source!r}; pass language=")
        for i, piece in enumerate(split_code(doc.page_content, lang, chunk_size, chunk_overlap)):
            chunks.append(make_chunk(doc, piece, STRATEGY, i, content_type="code", language=lang.value))
    return log_done(STRATEGY, documents, chunks)
