"""Configuration and record types shared by the chunking subtasks."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class ChunkConfig:
    """Size rules, in tokens. Starting points to be tuned on a question set."""
    target_tokens: int = 400  # text chunks are packed up to this size
    max_tokens: int = 800  # no text chunk exceeds this (unless one word does)
    min_tokens: int = 100  # smaller text chunks are merged with a sibling
    overlap_ratio: float = 0.12  # share of target_tokens repeated when text is cut by size
    max_table_tokens: int = 800  # larger tables are split by rows, header repeated
    max_diagram_tokens: int = 1500  # larger PlantUML is kept in metadata only

    @property
    def overlap_tokens(self) -> int:
        return int(self.target_tokens * self.overlap_ratio)


@dataclass
class Chunk:
    """One retrieval unit. `text` is verbatim Markdown; `embedding_text` is
    what should be embedded (heading path + text)."""
    chunk_type: str  # "text" | "table" | "diagram"
    text: str
    heading_path: list[str]
    section_number: str = ""
    chunk_id: str = ""
    chunk_index: int = -1
    doc_id: str = ""
    document_title: str = ""
    release: str = ""
    status: str = ""
    entities: list[str] = field(default_factory=list)
    token_count: int = 0
    requirement_ids: list[str] = field(default_factory=list)
    caption: str = ""
    table_id: str = ""
    figure_id: str = ""
    svg_path: str = ""
    plantuml: str = ""
    plantuml_truncated: bool = False
    related_chunk_ids: list[str] = field(default_factory=list)
    overlap_chars: int = 0  # leading characters repeated from the previous chunk
    merged_headings: list[str] = field(default_factory=list)  # sections folded in by merging
    # Ownership, filled by the ingestion pipeline (TASK-202); empty when chunking bare Markdown.
    workspace_id: str = ""
    process_id: str = ""
    source_filename: str = ""
    source_format: str = ""

    @property
    def embedding_text(self) -> str:
        return f"[{' > '.join(self.heading_path)}]\n{self.text}"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["embedding_text"] = self.embedding_text
        return data
