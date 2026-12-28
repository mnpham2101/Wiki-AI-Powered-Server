# Phase 4 — Reports Plan

Plan: `write-phase-4-reports`
Scope: documentation only. Phase 4 code, tests and the plan document already exist ([phase-4-chroma-vector-store.md](phase-4-chroma-vector-store.md)). Every statement, snippet and test result in the reports must be checked against the code and a real test run.

## Deliverables

| Task | Output | Depends on |
|---|---|---|
| TASK-M1-P4-REPORT-SVG | Three diagrams in `docs/assets/`: `phase-4-system-sequence-embedding-doc.svg`, `phase-4-report-ai-module.svg`, `phase-4-report-collections.svg` | none |
| TASK-M1-P4-REPORT-OVERALL | `docs/reports/Phase4_Overall_report.md` | SVG task |
| TASK-M1-P4-REPORT-41 | `docs/reports/Phase4_1_Chroma_Steps_report.md` (P4-01 to P4-09) | none |
| TASK-M1-P4-REPORT-42 | `docs/reports/Phase4_2_Stores_report.md` (P4-10 to P4-13) | none |
| TASK-M1-P4-REPORT-43 | `docs/reports/Phase4_3_Embedding_Service_report.md` (4.3a, 4.3b, 4.3c, 4.3e; **not** 4.3d) | none |

The SVG task, 4.1, 4.2 and 4.3 run in parallel (different files). The overall report runs after the SVG task.

## Content rules

**Overall report**
- Explain Chroma as a concept: what an item holds (string id, string document, JSON-like metadata, embedding vector) and what each part is used for.
- Explain the Chroma hierarchy (tenant, database, collection, records) and how this project uses collection names as namespaces.
- Explain the embedding function as a concept only; the implementation is described in the 4.1 report.
- HLD diagrams: (1) system view with only the calls and APIs added in this phase; (2) AI module only, with the components added in this phase; (3) the assignment of users and the shared knowledge to collections and namespaces.
- Known limitations of the phase as a whole.

**Subphase reports (4.1, 4.2)**
- The HLD part references the overall report.
- Detailed design: the commands to run the tests and the real expected results; for 4.1, how the embedding function is built from the env file; one or two lines of the key Chroma call for each step (for example `client.get_or_create_collection(name=name, embedding_function=ef, configuration=COSINE)`), not whole helper functions.
- No "business decision" section.

**4.3 report**
- One document for 4.3a, 4.3b, 4.3c and 4.3e.
- Detailed design focuses on `EmbeddingService`, `BackendClient` and the configurable chunk size.
- 4.3d (log-sequence integration test) is not explained.
