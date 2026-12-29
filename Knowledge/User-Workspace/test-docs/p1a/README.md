# Phase 1A mock documents (integration tests)

Fictional content only. Used by `AI-Harness/backend/tests/` (Phase 1A). Tests read these bytes
and upload them through the API into a `tmp_path` workspace; nothing here is modified.

| File | Used for | Distinctive details asserted by tests |
|---|---|---|
| `travel-policy-v1.md` | M1-R01 upload / view (version 1) | `Version 1.0`, `TRV-2026-A`, `42 EUR`, `120 EUR`, `Team Lead`, ext `2231` |
| `travel-policy-v2.md` | M1-R01 replace (version 2) | `Version 2.0`, `TRV-2026-B`, `57 EUR`, `145 EUR`, `Finance Partner`, ext `3390` |
| `lab-safety-handbook.md` | M1-R03 curation → Core-KB | `Revision R7`, `SAF-R7-0912`, `3 people`, `18 litres`, ext `4417` |
| `lab-safety-handbook-r8.md` | manual test guide: replacement for Core-KB version 8.0 | `Revision R8` |
| `meeting-notes.txt` | M1-R01 list (second file, `.txt` type) | `D-118`, `A-77` |
| `../test-assets/p1a/upload-replace-flow.svg` | M1-R01 upload of an SVG (bytes preserved) | `<title>Upload and replace flow</title>`, `DGM-P1A-0042` |
