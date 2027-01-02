---
name: report
description: Write a phase, subphase or milestone report checked against the code and a real test run.
argument-hint: "<overall, phase or subphase>"
disable-model-invocation: true
---

# /report

What to report: $ARGUMENTS

Run the scripts with the **Bash tool**, never PowerShell: `"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh" <script> …`

## Which report

| Report | File in `AI-Harness/docs/reports/` | Template |
|---|---|---|
| Phase overall | `M<m>-Phase<p>_Overall_report.md` | [overall-template.md](overall-template.md) |
| Subphase | `M<m>-Phase<p>_<n>_<name>_report.md` | [subphase-template.md](subphase-template.md) |
| Milestone | `Milestone<m>-report.md` | System design, core features, AI technology table, limitations, suggested features, bugs |

Existing M1 reports have no `M1-` prefix; keep their names.

## Steps

1. Read the plan, then the code and commits of its tasks. With no argument, ask which report.
2. Write a short report plan (deliverables, diagrams, content rules) and show it.
3. Run the test suites and keep the real output. Never quote a count you did not see.
4. Write the report from the template, following `.claude/rules/reports.md`.
5. Start a separate agent that checks every claim, snippet and number against the code. Fix what it finds, then show the report.
6. For an overall report, run `doc_lint.py <report>`.

## The status table

Every M2 or later overall report has it, with one row per subphase, including subphases without their own report. `/requirement` and `/make-plan` read it to decide what may still change, so it must be true.

- Task IDs are written in full.
- Status is `Done`, `Partial` or `Not started`. Name the done tasks of a `Partial` row in the text below the table.
- An overall report may be written before the phase is finished.
