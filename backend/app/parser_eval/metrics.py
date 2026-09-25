"""Subtask 2: turn expected and actual content into numbers and a verdict.

Recall is the gate: expected words (or cells) that reach a chunk, divided by
expected. Words a chunk adds (heading paths, overlap) are never penalised.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from app.chunking import Chunk

from .oracle import Expected, words

_MISSING_SAMPLE = 10



@dataclass
class EvalConfig:
    """Pass marks. Golden fixtures must be lossless; real documents get a bound."""
    min_text_recall: float = 1.0
    min_cell_recall: float = 1.0


@dataclass
class TextScore:
    expected: int
    found: int
    missing_sample: list[str] = field(default_factory=list)

    @property
    def recall(self) -> float:
        return self.found / self.expected if self.expected else 1.0


@dataclass
class TableScore:
    expected_tables: int
    table_chunk_groups: int  # distinct header rows among table chunks
    cells_expected: int
    cells_found: int
    tables_out_of_order: int = 0
    missing_cells_sample: list[str] = field(default_factory=list)

    @property
    def cell_recall(self) -> float:
        return self.cells_found / self.cells_expected if self.cells_expected else 1.0


@dataclass
class FileVerdict:
    passed: bool
    reasons: list[str] = field(default_factory=list)


def chunk_words(chunks: list[Chunk]) -> Counter:
    """Words the chunks carry: their text, plus each distinct heading once.

    A heading is stored in `heading_path` (and embedded), not in `text`, and is
    repeated on every chunk below it, so each distinct heading counts once.
    """
    counted = Counter(w for c in chunks for w in words(f"{c.text} {c.plantuml}"))
    headings = {tuple(c.heading_path[:i + 1]) for c in chunks for i in range(len(c.heading_path))}
    counted.update(w for path in headings for w in words(path[-1]))
    return counted


def text_recall(expected: Expected, chunks: list[Chunk]) -> TextScore:
    got = chunk_words(chunks)
    deficit = {w: n - got[w] for w, n in expected.words.items() if got[w] < n}
    total = sum(expected.words.values())
    missing = sorted(deficit, key=lambda w: (-deficit[w], w))[:_MISSING_SAMPLE]
    return TextScore(expected=total, found=total - sum(deficit.values()), missing_sample=missing)


def table_integrity(expected: Expected, chunks: list[Chunk]) -> TableScore:
    table_chunks = [c for c in chunks if c.chunk_type == "table"]
    haystack = " ".join(" ".join(words(c.text)) for c in table_chunks)
    headers = {c.text.strip().splitlines()[0].strip() for c in table_chunks if c.text.strip()}

    cells_expected = cells_found = out_of_order = 0
    missing: list[str] = []
    for table in expected.tables:
        cursor = 0
        ordered = True
        for row in table:
            row_start = None
            for cell in row:
                needle = " ".join(words(cell))
                if not needle:
                    continue
                cells_expected += 1
                if needle in haystack:
                    cells_found += 1
                    if row_start is None:
                        row_start = haystack.find(needle, cursor)
                        if row_start == -1:
                            ordered = False
                        else:
                            cursor = row_start
                elif len(missing) < _MISSING_SAMPLE:
                    missing.append(cell)
        out_of_order += not ordered
    return TableScore(len(expected.tables), len(headers), cells_expected, cells_found,
                      out_of_order, missing)


def judge(text: TextScore, tables: TableScore, config: EvalConfig | None = None) -> FileVerdict:
    config = config or EvalConfig()
    reasons = []
    if text.recall < config.min_text_recall:
        reasons.append(f"text recall {text.recall:.4f} below {config.min_text_recall}")
    if tables.cell_recall < config.min_cell_recall:
        reasons.append(f"table cell recall {tables.cell_recall:.4f} below {config.min_cell_recall}")
    if tables.expected_tables and not tables.table_chunk_groups:
        reasons.append(f"{tables.expected_tables} table(s) in the source, no table chunk produced")
    if tables.tables_out_of_order:
        reasons.append(f"{tables.tables_out_of_order} table(s) have rows out of source order")
    return FileVerdict(passed=not reasons, reasons=reasons)
