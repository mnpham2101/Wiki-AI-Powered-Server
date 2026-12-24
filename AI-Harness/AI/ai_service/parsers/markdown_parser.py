"""Preserve Markdown content and collect image and inline SVG metadata."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from langchain_core.documents import Document

from ai_service.parsers.base import ParseError, base_metadata, log_parse_done, require_file, to_json
from ai_service.parsers.svg_parser import svg_text_parts


IMAGE_RE = re.compile(r'!\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+"[^"]*")?\s*\)')
SVG_BLOCK_RE = re.compile(r"<svg\b.*?</svg>", re.S | re.I)
H1_RE = re.compile(r"^#[ \t]+([^\r\n]+)$", re.M)
TAG_RE = re.compile(r"<[^>]+>")


def inline_svg_text(block: str) -> str:
    try:
        parts = svg_text_parts(ET.fromstring(block))
    except ET.ParseError:
        return " ".join(TAG_RE.sub(" ", block).split())
    return " | ".join(part for part in (parts["title"], parts["desc"], *parts["labels"]) if part)


def parse_markdown(path: str | Path) -> list[Document]:
    file_path = require_file(path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ParseError(f"cannot read Markdown {file_path.name}: {exc}") from exc

    images = [{"alt": alt, "path": source} for alt, source in IMAGE_RE.findall(text)]
    svgs = [inline_svg_text(block) for block in SVG_BLOCK_RE.findall(text)]
    heading = H1_RE.search(text)
    metadata = base_metadata(file_path.name, "md")
    metadata.update(
        title=heading.group(1).strip() if heading else "",
        image_refs=to_json(images),
        image_count=len(images),
        inline_svgs=to_json(svgs),
        inline_svg_count=len(svgs),
    )
    return log_parse_done([Document(page_content=text, metadata=metadata)], file_path.name, "md")
