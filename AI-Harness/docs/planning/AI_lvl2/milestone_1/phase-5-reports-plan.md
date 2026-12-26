# Phase 5 — Reports Plan

Plan: `write-phase-5-reports`
Scope: documentation only. Phase 5 code, tests and the plan document already exist ([phase-5-retrieval-dense-sparse.md](phase-5-retrieval-dense-sparse.md)). Every statement, snippet and test result in the reports must be checked against the code and a real test run. Structure and style follow the Phase 3 and Phase 4 reports.

## Deliverables

| Task | Output | Depends on |
|---|---|---|
| TASK-M1-P5-REPORT-SVG | Three diagrams in `docs/assets/`: `phase-5-report-system.svg`, `phase-5-report-ai-module.svg`, `phase-5-report-strategies.svg` | none |
| TASK-M1-P5-REPORT-52 | `docs/reports/Phase5_2_Strategies_report.md` (P5-03, P5-04) | none |
| TASK-M1-P5-REPORT-53 | `docs/reports/Phase5_3_Service_API_report.md` (P5-05, P5-06, P5-07) | none |
| TASK-M1-P5-REPORT-OVERALL | `docs/reports/Phase5_Overall_report.md` | SVG task |

Only 5.2 and 5.3 get a detailed report. 5.1 (corpus, result model, scope) is covered inside the overall report.

## Content rules

**Overall report**
- Concept: explain the two retrieval strategies (dense, sparse), how to choose, the scope rule and the score meaning
- The API call: `POST /ai/retrieve` request, response, status codes, and real calls that show each strategy and the isolation
- HLD diagrams: (1) system view with only the call and APIs added in this phase; (2) AI module view; (3) the two retrieval lanes
- Known limitations of the phase as a whole

**5.2 and 5.3 reports**
- The HLD part references the overall report
- Detailed design: the commands to run the tests and the real expected results; one or two lines of the key call for each step
- No "business decision" section
