# TASK-203 Breakdown — Parser Verification and Loss Report

**Task list entry:** Test the document parsers to ensure no text or table is
lost (Pham Ngoc Minh, 11/09–12/09/2026, deliverable: *Parser Test Report*).
TASK-202 shipped the parsers with unit tests; this task measures how faithful
they are and publishes the result.

# Introduction

## What TASK-203 is

TASK-203 is the **quality gate on the ingestion front door**. TASK-202 turns a
DOCX, PDF, Markdown or text file into chunks. If a parser silently drops a
paragraph or flattens a table, retrieval later answers from an incomplete
document and nobody can tell why. TASK-203 answers one question with evidence:
*for a given source file, how much of its text and how many of its tables reach
the chunks?*

The existing safeguards do not answer it:

| Safeguard | Task | What it proves | What it cannot see |
| --- | --- | --- | --- |
| `verify_coverage` at ingest | 201-a / 202 | Every line of the **parsed Markdown** is in some chunk | Anything the parser dropped **before** it wrote the Markdown |
| Parser unit tests | 202 | Behaviour on tiny hand-built fixtures | Real-world layout, and how much is lost overall |

Both compare the pipeline with its own intermediate output. A parser that skips
a table entirely passes both, because the table is not in the Markdown, so it
is not expected in the chunks. TASK-203 closes that gap by comparing the chunks
with the **source file**, using an extractor that shares no code with the
parser under test.

```
source file ──► [ independent oracle ] ──► expected words and tables ─┐
     │                                                                ├─► compare ──► loss report
     └────────► [ TASK-202 ingest_document ] ──► chunks ──────────────┘
```

## Why "no text or table is lost" needs its own definition

Not every difference is a defect. A parser is *supposed* to drop page headers
and footers, page numbers and Markdown syntax, and the chunker *adds* overlap
and heading paths. A raw diff would drown real loss in noise. So the task fixes
the rules up front:

- **Compared as words.** Text is reduced to lower-case alphanumeric words, so
  pipes, `#`, bullets and whitespace never count as loss.
- **Recall is the gate.** *Expected words that reach a chunk / expected
  words.* Extra words (heading paths, overlap) are not penalised; missing
  words are.
- **Tables are checked cell by cell.** Every source cell must appear in a
  `table` chunk, and the count of tables must match. A table that becomes
  prose is a failure even if its words survive.
- **Allowed drops are named and counted.** Repeating page furniture (headers,
  footers, page numbers) is excluded from the expectation and listed in the
  report, so the reader can see what was ignored on purpose.

## What it delivers

- An independent **oracle** that reads the source file by a different route
  from the parsers and yields the expected words and tables.
- **Metrics** for text recall and table integrity, and a per-file verdict.
- A **corpus** of generated documents with known content (merged and nested
  cells, lists, page furniture, columns) plus the real AUTOSAR PDFs when present.
- A runnable **report generator** and the committed **Parser Test Report**.
- **Regression tests** that fail when recall falls below the agreed threshold.

## What it does not do

Fix parsers speculatively (defects found are fixed in their own commits, see
Subtask 7), evaluate retrieval quality (TASK-302), OCR scanned PDFs, or
measure how good the chunk *boundaries* are (TASK-201-a tuning).

# Concept

## 1. The oracle must be independent

A check is only meaningful if it can disagree with the code it checks. If the
oracle used the same library call as the parser, both would drop the same
content and the test would pass. So each format gets an extractor built a
different way:

| Format | Parser under test | Oracle |
| --- | --- | --- |
| DOCX | `python-docx` object model | the raw `word/document.xml` (`w:t` runs, `w:tbl` rows and cells) read with `zipfile` and `lxml` |
| PDF (generic and AUTOSAR) | PyMuPDF text blocks | `pypdf` page text |
| Markdown / text | the reader in `parsers/plain.py` | the file's own text, tables from its pipe rows |

The oracle is deliberately simple and forgiving. It over-reports a little
(for example, it counts words a parser legitimately removes as furniture);
that is handled by the *allowed drops* rule, not by making the oracle clever.

## 2. Text recall

Both sides are turned into a multiset of words (`Counter`). Multiset, not set,
so a paragraph that appears three times in the source and once in the chunks is
loss. For every file the report gives expected words, found words, recall and
the first missing words, which is what a developer needs to locate the bug.

## 3. Table integrity

For each table the oracle finds, the check asks:

1. Is there a `table` chunk whose text contains every cell? (cell recall)
2. Do the rows appear in source order?
3. Is a table chunk produced at all when the source has tables?

Merged cells are a known trap: DOCX stores a merged cell once, while the
TASK-202 parser repeats it into each spanned cell. The check therefore looks
for each **cell text** in the table chunks rather than comparing the grid.

## 4. Where the numbers come from

Two kinds of input, reported separately because they answer different
questions:

- **Golden fixtures**, generated in code with known content. Recall must be
  100%; any miss is a bug with a reproducible file.
- **Real documents**, the AUTOSAR PDFs kept in `tmp/`. Recall here is a
  measurement, not a proof, because the oracle is itself approximate. These
  runs are skipped when the files are absent, like the TASK-202 sample tests.

## Key concepts

| Term | Meaning here |
| --- | --- |
| Oracle | An extractor independent of the parser, giving the expected content. |
| Recall | Expected words (or cells) that appear in the chunks / expected total. |
| Allowed drop | Content a parser removes on purpose: repeated headers, footers, page numbers. |
| Golden fixture | A generated file whose true content is known exactly. |
| Loss report | The per-file table of recall, table integrity and missing words. |

# Design decisions

- **New package, not new pipeline code.** `backend/app/parser_eval/` imports
  `ingestion` and never the reverse. Evaluation is a consumer of the public
  API (`ingest_document`), so it tests what the upload API will call.
- **No new dependency.** `pypdf`, `python-docx` and `pymupdf` are already in
  `requirements.txt`; `lxml` ships with `python-docx`.
- **Thresholds live in one place.** A single config holds the pass marks
  (100% on golden fixtures, 97% on real PDFs) so tests
  and the report agree.
- **The report is generated, not hand-written.** `parser_test_report.md`
  (beside the breakdowns) comes from the runner; a person only reads and
  commits it.
- **Fixtures are generated, not stored.** Same approach as TASK-202: DOCX built
  with `python-docx`, PDFs with PyMuPDF, so the repository holds no binaries.

Package: `backend/app/parser_eval/` (new). Tests in `backend/tests/parser_eval/`.

# Subtasks

Each subtask = one objective = one commit (`Task-ID: TASK-203`), tests
alongside.

## ✅ [x] Subtask 1 — Independent oracle

**Objective:** read a source file by a route independent of the parsers.

- `oracle.py`: `expected_content(path) -> Expected` with `words`
  (`Counter[str]`), `tables` (table, row, cell text) and `allowed_drops`.
- DOCX through `zipfile` + `lxml`; PDF through `pypdf`; Markdown and text
  directly. Format is chosen by extension and content, not by importing the
  ingestion detector.
- `words(text)`: the shared tokeniser (lower-case alphanumeric runs).
- PDF page furniture (lines repeating on at least 60% of pages of a document of
  three or more pages, digits masked) is removed and returned as the
  *allowed drops* list.

## ✅ [x] Subtask 2 — Comparison metrics

**Objective:** turn "expected" and "actual" into numbers and a verdict.

- `metrics.py`: `chunk_words(chunks)`, `text_recall(expected, chunks) ->
  TextScore` (expected, found, recall, first missing words),
  `table_integrity(expected_tables, chunks) -> TableScore` (table count,
  cells expected and found, rows in order).
- `FileVerdict` combining both against `EvalConfig` thresholds; the config
  holds the pass marks.

## ✅ [x] Subtask 3 — Golden fixture corpus

**Objective:** documents with known content that stress the parsers.

- `corpus.py`: builders returning `(path, description)` for DOCX with
  headings, lists, merged cells and a table between paragraphs; PDFs with a
  ruled table, repeating header/footer, multiple columns of text and a
  wide table; Markdown with nested lists and a table; plain text.
- Each builder documents the trap it sets, so a failure names the case.

## ✅ [x] Subtask 4 — Real-document runs

**Objective:** measure on documents nobody built for the test.

- `runner.py`: `evaluate_file(path) -> FileResult` (ingest, oracle, scores)
  and `evaluate_corpus(paths) -> list[FileResult]`. An `IngestionError` is a
  failed result with its reason, not a crash.
- Real documents are passed to the runner by path (the AUTOSAR PDFs in `tmp/`);
  a missing file is recorded as `skipped: not available`.
- Result: three real AUTOSAR PDFs at 98.05%–99.28% text recall. The gap is
  `pypdf` splitting kerned capitals (`T emplate`) and label text inside UML
  diagrams, which becomes PlantUML plus SVG rather than chunk text.

## ✅ [x] Subtask 5 — Report generator and CLI

**Objective:** produce the deliverable.

- `report.py`: `render_report(results) -> str`, the Markdown Parser Test Report
  (summary, per-format table, per-file detail, allowed drops, missing-word
  samples, method and limits).
- `python -m app.parser_eval [files...] [--out parser_test_report.md]` (run
  from `backend/`): golden fixtures always, plus any files given; exits 1 when
  any file fails its verdict.

## ✅ [x] Subtask 6 — Regression tests

**Objective:** keep the guarantee after this task ends.

- `backend/tests/parser_eval/`: oracle unit tests (independence cases such as a
  table the parser could drop), metric tests on hand-made chunks, and a corpus
  test that asserts every golden fixture passes its thresholds.
- Tests must fail when a parser is broken on purpose (for example, by dropping
  tables), so they are proven able to detect loss.

## ✅ [x] Subtask 7 — Fix defects and publish the report

**Objective:** act on what the measurement finds, then commit the evidence.

- Any golden-fixture failure is a parser bug: one `fix:` commit per defect,
  with a test that reproduces it, before the report is generated.
- Found and fixed: a table nested inside a DOCX cell was dropped with only a
  warning; its rows are now flattened into the outer cell. Two oracle defects
  found on real files were fixed the same way: headings live in
  `heading_path`, and pages before the first outline entry are allowed drops.
- Real-document shortfalls that are parser bugs get the same treatment;
  those caused by the oracle or by allowed drops are documented in the report
  instead.
- Commit the generated `parser_test_report.md` and mark TASK-203 done in
  `tasklist.md`.

# Out of scope

- Scanned PDFs and OCR (already a warning in TASK-202).
- Diagram extraction from DOCX and generic PDF.
- Retrieval accuracy and chunk-boundary tuning (TASK-302, TASK-201-a).
- Formats beyond PDF, DOCX, Markdown and text.

# Suggested order and commits

Document changes first: this breakdown, then one subtask per commit,
1 → 2 → 3 → 4 → 5 → 6 → 7, with each subtask's tests in the same commit as its
code. Defects found by the corpus were fixed in `fix:` commits as they
appeared, before the final report commit. Per
[.claude/commit-template.md](../../.claude/commit-template.md): one objective per
commit, all with `Task-ID: TASK-203`.

The branch starts from `Task-202`, because this task imports the ingestion
package that branch introduces. Merge order: `Task-202` first, then
`Task-203`.
