# Parser Test Report

Result of TASK-203: how much of each source file's text and tables reaches the chunks.

## Summary

- Files evaluated: 12 (9 golden fixtures, 3 real documents)
- Passed: 12
- Failed: 0
- Skipped (not available): 0

## Method

Each file is ingested with `ingest_document` and read a second time by an
oracle that shares no code with the parsers: DOCX from the raw XML, PDF through
`pypdf`, Markdown and text directly. Text is compared as a multiset of
lower-case alphanumeric words, so extra words (heading paths, overlap) never
count and a sentence repeated three times must still appear three times.
Tables are compared cell by cell against the `table` chunks.

## Golden fixtures

Generated files with known content. Pass mark: 100% recall.

| File | Format | Words | Text recall | Tables | Cell recall | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| docx_structure.docx | docx | 36 | 100.00% | 1 | 100.00% | pass |
| docx_merged_cells.docx | docx | 11 | 100.00% | 1 | 100.00% | pass |
| docx_repeats.docx | docx | 43 | 100.00% | 2 | 100.00% | pass |
| docx_nested_table.docx | docx | 8 | 100.00% | 1 | 100.00% | pass |
| pdf_furniture.pdf | pdf | 22 | 100.00% | 0 | 100.00% | pass |
| pdf_table.pdf | pdf | 23 | 100.00% | 0 | 100.00% | pass |
| pdf_columns.pdf | pdf | 22 | 100.00% | 0 | 100.00% | pass |
| markdown_nested.md | markdown | 24 | 100.00% | 1 | 100.00% | pass |
| plain_notes.txt | text | 9 | 100.00% | 0 | 100.00% | pass |

## Real documents

AUTOSAR PDFs. Pass mark: 97% recall (see limits).

| File | Format | Words | Text recall | Tables | Cell recall | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| AUTOSAR_CP_RS_ADCDriver.pdf | autosar_pdf | 4429 | 99.28% | 0 | 100.00% | pass |
| AUTOSAR_CP_RS_I2CDriver.pdf | autosar_pdf | 1434 | 98.05% | 0 | 100.00% | pass |
| AUTOSAR_AP_EXP_SWArchitecture.pdf | autosar_pdf | 41314 | 98.19% | 0 | 100.00% | pass |

## Details

### docx_structure.docx

- Trap: headings, bullet and numbered lists, a table between paragraphs.

### docx_merged_cells.docx

- Trap: vertically and horizontally merged cells.

### docx_repeats.docx

- Trap: a sentence repeated three times, two tables with paragraphs between.

### docx_nested_table.docx

- Trap: a table nested inside a table cell.

### pdf_furniture.pdf

- Trap: repeating header and page-number footer on every page.
- Allowed drop: ACME Confidential Specification.
- Allowed drop: Page # of #.

### pdf_table.pdf

- Trap: a ruled table between paragraphs.

### pdf_columns.pdf

- Trap: two text columns side by side.

### markdown_nested.md

- Trap: nested list and a pipe table.

### plain_notes.txt

- Trap: text with no headings.

### AUTOSAR_CP_RS_ADCDriver.pdf

- Most-missing words: `t`, `emplate`, `o`, `y`, `ma`, `al`, `emplates`, `legall`, `ooling`, `ransformer`.
- Allowed drop: # of # Document ID #: AUTOSAR_CP_RS_ADCDriver.
- Allowed drop: AUTOSAR CP R#-#.
- Allowed drop: Requirements on ADC Driver.
- Allowed drop: pages 1-5: front matter before the first outline section.

### AUTOSAR_CP_RS_I2CDriver.pdf

- Most-missing words: `t`, `emplate`, `o`, `arget`, `4`, `emplates`, `initialization`, `ooling`, `ransmission`, `standardizationt`.
- Allowed drop: # of # Document ID #: AUTOSAR_CP_RS_I#CDriver.
- Allowed drop: AUTOSAR CP R#-#.
- Allowed drop: Requirements on I#C Driver.
- Allowed drop: pages 1-3: front matter before the first outline section.

### AUTOSAR_AP_EXP_SWArchitecture.pdf

- Most-missing words: `daemon`, `s`, `t`, `cluster`, `es`, `y`, `actors`, `race`, `ransport`, `package`.
- Allowed drop: # of # Document ID #: AUTOSAR_AP_EXP_SWArchitecture.
- Allowed drop: AUTOSAR AP R#-#.
- Allowed drop: Architecture.
- Allowed drop: Explanation of Adaptive Platform Software.
- Allowed drop: pages 1-6: front matter before the first outline section.

## Limits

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
- Real documents are a measurement, not a proof. Golden fixtures are exact.
