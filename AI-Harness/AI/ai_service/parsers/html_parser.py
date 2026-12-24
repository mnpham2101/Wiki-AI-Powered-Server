"""Extract the title and text of an HTML document without a model."""

from pathlib import Path

from bs4 import BeautifulSoup
from langchain_core.documents import Document

from ai_service.parsers.base import ParseError, base_metadata, log_parse_done, require_file


def html_document(markup: str | bytes, metadata: dict[str, str | int]) -> Document:
    soup = BeautifulSoup(markup, "html.parser")
    title = " ".join(soup.title.get_text().split()) if soup.title else ""
    for element in soup.find_all(["head", "script", "style", "template"]):
        element.decompose()
    body = soup.body if soup.body is not None else soup
    text = " ".join(body.get_text(" ", strip=True).split())
    return Document(page_content=text, metadata={**metadata, "title": title})


def parse_html(path: str | Path) -> list[Document]:
    file_path = require_file(path)
    try:
        markup = file_path.read_bytes()
    except OSError as exc:
        raise ParseError(f"cannot read HTML {file_path.name}: {exc}") from exc
    docs = [html_document(markup, base_metadata(file_path.name, "html"))]
    return log_parse_done(docs, file_path.name, "html")
