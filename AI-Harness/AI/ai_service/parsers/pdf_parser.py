"""Read text-based PDFs as one Document per zero-based page."""

from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from pypdf.errors import PdfReadError

from ai_service.parsers.base import ParseError, base_metadata, log_parse_done, require_file


def parse_pdf(path: str | Path) -> list[Document]:
    file_path = require_file(path)
    try:
        pages = PyPDFLoader(str(file_path), mode="page").load()
    except (PdfReadError, OSError, ValueError, NotImplementedError) as exc:
        raise ParseError(f"cannot read PDF {file_path.name}: {exc}") from exc

    docs = [
        Document(page_content=page.page_content, metadata=base_metadata(file_path.name, "pdf", index))
        for index, page in enumerate(pages)
    ]
    return log_parse_done(docs, file_path.name, "pdf")
