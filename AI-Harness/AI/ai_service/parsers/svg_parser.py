"""Extract titles, descriptions and visible text labels from SVG files."""

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import TypedDict

from langchain_core.documents import Document

from ai_service.parsers.base import ParseError, base_metadata, log_parse_done, require_file, to_json


class SvgText(TypedDict):
    title: str
    desc: str
    labels: list[str]


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def svg_text_parts(root: ET.Element) -> SvgText:
    title, desc = "", ""
    labels = []
    for element in root.iter():
        name = _local_name(element.tag)
        if name not in {"title", "desc", "text"}:
            continue
        text = " ".join("".join(element.itertext()).split())
        if name == "title" and not title:
            title = text
        elif name == "desc" and not desc:
            desc = text
        elif name == "text" and text:
            labels.append(text)
    return {"title": title, "desc": desc, "labels": labels}


def svg_to_text(parts: SvgText) -> str:
    if not any(parts.values()):
        return ""
    lines = [f"SVG diagram: {parts['title']}", f"Description: {parts['desc']}", "Labels:"]
    lines.extend(f"- {label}" for label in parts["labels"])
    return "\n".join(lines)


def parse_svg(path: str | Path) -> list[Document]:
    file_path = require_file(path)
    try:
        root = ET.parse(file_path).getroot()
        if _local_name(root.tag) != "svg":
            raise ParseError(f"invalid SVG {file_path.name}: expected an svg root element")
    except (ET.ParseError, OSError, ValueError) as exc:
        raise ParseError(f"invalid SVG {file_path.name}: {exc}") from exc

    parts = svg_text_parts(root)
    metadata = base_metadata(file_path.name, "svg")
    metadata.update(title=parts["title"], desc=parts["desc"], text_labels=to_json(parts["labels"]))
    docs = [Document(page_content=svg_to_text(parts), metadata=metadata)]
    return log_parse_done(docs, file_path.name, "svg")
