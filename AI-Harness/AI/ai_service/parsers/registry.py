"""Select a document parser by file extension or URL scheme."""

from pathlib import Path

from langchain_core.documents import Document

from ai_service.parsers.base import UnsupportedFormatError
from ai_service.parsers.html_parser import parse_html
from ai_service.parsers.markdown_parser import parse_markdown
from ai_service.parsers.pdf_parser import parse_pdf
from ai_service.parsers.svg_parser import parse_svg
from ai_service.parsers.web_parser import parse_website


PARSERS = {
    ".htm": parse_html,
    ".html": parse_html,
    ".markdown": parse_markdown,
    ".md": parse_markdown,
    ".pdf": parse_pdf,
    ".svg": parse_svg,
}


def is_url(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))


def parse(path_or_url: str | Path) -> list[Document]:
    if isinstance(path_or_url, str) and is_url(path_or_url):
        return parse_website(path_or_url)
    path = Path(path_or_url)
    suffix = path.suffix.lower()
    parser = PARSERS.get(suffix)
    if parser is None:
        raise UnsupportedFormatError(
            f"unsupported file type '{suffix or '(none)'}'; "
            f"supported: {', '.join(PARSERS)} or an http(s) URL"
        )
    return parser(path)
