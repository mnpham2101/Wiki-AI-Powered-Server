"""Subtask 5: render the Parser Test Report as Markdown."""
from __future__ import annotations

from .runner import FileResult

_METHOD = """\
Each file is ingested with `ingest_document` and read a second time by an
oracle that shares no code with the parsers: DOCX from the raw XML, PDF through
`pypdf`, Markdown and text directly. Text is compared as a multiset of
lower-case alphanumeric words, so extra words (heading paths, overlap) never
count and a sentence repeated three times must still appear three times.
Tables are compared cell by cell against the `table` chunks."""

_LIMITS = """\
- The PDF oracle is approximate. `pypdf` sometimes splits a word at a kerned
  capital (`T emplate`), which shows as a few lost single-letter words that are
  not real loss.
- Pages before the first outline entry (cover, disclaimer, contents) and
  repeating headers, footers and page numbers are dropped on purpose and are
  listed under *Allowed drops*, not counted as loss.
- Table integrity is only measured where the oracle can see tables (DOCX and
  Markdown); PDF tables are covered through text recall.
- Text inside diagrams is only partly carried: a diagram becomes PlantUML plus
  an SVG, so labels such as UML stereotypes on a page figure can be missing
  from the chunk text. This is the main source of the real-document gap.
- Real documents are a measurement, not a proof. Golden fixtures are exact."""


def render_report(golden: list[FileResult], real: list[FileResult]) -> str:
    everything = golden + real
    evaluated = [r for r in everything if not r.skipped]
    failed = [r for r in evaluated if not r.verdict.passed]
    lines = ["# Parser Test Report", "",
             "Result of TASK-203: how much of each source file's text and tables reaches the chunks.", "",
             "## Summary", "",
             f"- Files evaluated: {len(evaluated)} ({len(golden)} golden fixtures, "
             f"{len([r for r in real if not r.skipped])} real documents)",
             f"- Passed: {len(evaluated) - len(failed)}",
             f"- Failed: {len(failed)}",
             f"- Skipped (not available): {len([r for r in everything if r.skipped])}", ""]
    lines += ["## Method", "", _METHOD, ""]
    lines += _section("Golden fixtures", "Generated files with known content. Pass mark: 100% recall.", golden)
    lines += _section("Real documents", "AUTOSAR PDFs. Pass mark: 97% recall (see limits).", real)
    lines += _details(everything)
    lines += ["## Limits", "", _LIMITS, ""]
    return "\n".join(lines)


def _section(title: str, note: str, results: list[FileResult]) -> list[str]:
    if not results:
        return []
    out = [f"## {title}", "", note, "",
           "| File | Format | Words | Text recall | Tables | Cell recall | Result |",
           "| --- | --- | ---: | ---: | ---: | ---: | --- |"]
    for r in results:
        if r.skipped:
            out.append(f"| {r.name} | - | - | - | - | - | skipped: {r.skipped} |")
            continue
        text, tables = r.text, r.tables
        result = "pass" if r.verdict.passed else "**FAIL**"
        out.append(f"| {r.name} | {r.format or '-'} | {text.expected if text else '-'} | "
                   f"{_pct(text.recall) if text else '-'} | {tables.expected_tables if tables else '-'} | "
                   f"{_pct(tables.cell_recall) if tables else '-'} | {result} |")
    return out + [""]


def _details(results: list[FileResult]) -> list[str]:
    out = ["## Details", ""]
    for r in results:
        notes = []
        if r.trap:
            notes.append(f"Trap: {r.trap}.")
        notes += [f"Failed: {reason}." for reason in r.verdict.reasons if not r.skipped]
        if r.text and r.text.missing_sample:
            notes.append("Most-missing words: " + ", ".join(f"`{w}`" for w in r.text.missing_sample) + ".")
        if r.tables and r.tables.missing_cells_sample:
            notes.append("Missing cells: " + ", ".join(f"`{c.strip()}`" for c in r.tables.missing_cells_sample) + ".")
        notes += [f"Allowed drop: {d}." for d in r.allowed_drops]
        notes += [f"Warning: {w}" for w in r.warnings]
        if notes:
            out += [f"### {r.name}", ""] + [f"- {n}" for n in notes] + [""]
    return out


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"
