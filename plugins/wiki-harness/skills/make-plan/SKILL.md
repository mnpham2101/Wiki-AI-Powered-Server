---
name: make-plan
description: Revise not-started plans or write new ones for approved requirements.
argument-hint: "[goal, phase or requirement file]"
disable-model-invocation: true
---

# /make-plan

Scope (may be empty): $ARGUMENTS

Plan the approved requirements. Decide yourself whether to revise a plan or write a new one.

## Scripts

Run them with the **Bash tool**, never PowerShell: `"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh" <script> …`

## What to plan

| Given | Plan |
|---|---|
| Nothing | `req_status.py uncovered` plus `req_status.py stale` |
| A goal or phase, such as `P3` | The same, limited to it |
| A requirement file | `req_status.py uncovered "<file>"` plus `stale` |

Never plan a `[draft]` requirement: say which ones are unapproved and why they are skipped. If nothing approved matches, say so and stop.

## What to write

Check each related plan with `req_status.py plans`. For a plan with an overall report, read its status section; for `unknown` tasks, read the whole report, and ask if it is still unclear.

| Status of the related plan | Action |
|---|---|
| Not started | Revise it |
| In progress | Leave it. Append a new plan after it and list the overlap as a conflict |
| Completed | Leave it. Write a new plan, inserted or appended |
| No related plan | Insert or append |

- Insert means a new file `phase-<p>a-<name>.md` with IDs `TASK-M<m>-P<p>A-<nn>`, before a plan that has not started. Later phases keep their numbers.
- Append means a new phase after the last one.
- Never change a task that is done or in progress, and never renumber. A task that depends on one is marked *draft: check dependency*.

## Steps

1. Select the requirements as above.
2. Read the related plans, their reports and the cross-phase contracts in the milestone README. Read code only for those contracts, never to decide what is done.
3. Write or revise the phase file from [phase-template.md](phase-template.md). One task has one objective, with its tests written first. Every task traces to requirement IDs, written out.
4. Update the milestone README: goals table, execution order, contracts and traceability matrix.
5. Run `doc_lint.py` on the files you edited and fix the findings in your own changes.
6. Show a summary table (plan file, revise or new, requirement IDs, tasks, effort) and **stop for approval**.

## After approval

Set `> Requirements baseline: <hash>` in each plan's header, where the hash is the latest commit that changed `AI-Harness/docs/requirements/` (`git log -1 --format=%h -- AI-Harness/docs/requirements`). Commit with `docs(planning): <what> [TASK-M<m>-P<p>-PLAN]`. Do not push.
