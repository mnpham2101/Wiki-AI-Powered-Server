---
name: requirement
description: Analyse a new source PDF against Project topics.pdf and draft requirement and plan changes.
argument-hint: "[new PDF file name]"
disable-model-invocation: true
model: claude-sonnet-5-6
effort: high
---

# /requirement

New source PDF (may be empty): $ARGUMENTS

Analyse the sources against the project's requirements and plans, draft the changes, report them and stop for approval. Decide yourself what is new and what is a revision; the user does not say.

## Inputs, in `AI-Harness/docs/`

| Input | Path |
|---|---|
| Base reference, **always read** | `planning/AI_lvl2/milestone_2/lvl2_course_materials/Project topics.pdf` |
| New PDF | Same folder, found by the name given |
| Requirements | `requirements/` |
| Plans and reports | `planning/AI_lvl2/milestone_<n>/`, `reports/` |

**Do not read the code.** Completed plans describe the code base; other plans describe intended work. Do not open source folders, tests, `milestone_2_backup` or `AI_lvl1`.

## Scripts

Run them with the **Bash tool**, never PowerShell:

`"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh" req_status.py <command>`

Commands: `changed`, `status [ID…]`, `uncovered [file]`, `stale`, `plans [--status S]`. Each prints JSON and changes nothing.

## Steps

1. Read both PDFs, at most 20 pages per read. Stop if one cannot be found or read. With no argument, analyse the base reference alone.
2. Run `req_status.py changed`. If unapproved `[draft]` requirements remain from an earlier run, stop and ask what to do with them. Then run `req_status.py plans`. For each related plan with an overall report, read its status section; for tasks marked `unknown`, read the whole report. If it is still unclear, ask.
3. Compare each item in the PDFs with the requirements and plans. Mark it *completed*, *in progress*, *planned*, *partial* or *missing*, with requirement ID, task ID and PDF page.
4. Edit the requirement files. Keep existing IDs. Put `[draft]` after the ID of each new or changed requirement and `[withdrawn]` after each withdrawn one. A milestone requirement is a table row (`| M2-R4.9 [draft] | … |`). A wholly new milestone gets its own file, `requirements/<n>. requirements_M<m>_<name>.md`, from [requirement-template.md](requirement-template.md).
5. Run `req_status.py changed`, then `status` for the changed IDs. Use this as the change list of the report.
6. For new requirements, propose the tech stack: library, the lesson that teaches it, the plan that already uses it, and the simplest alternative.
7. Draft the plan changes by the rules below. New plan files follow `${CLAUDE_PLUGIN_ROOT}/skills/make-plan/phase-template.md`. Run `"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh" doc_lint.py <files>` on every file you edited and fix the findings in your own changes.
8. Write `AI-Harness/docs/requirements/analysis/<YYYY-MM-DD>-<pdf name>.md` from [report-template.md](report-template.md) and show it.
9. **Stop.** Commit nothing until the user approves.

## Plan changes

| Change | When | How |
|---|---|---|
| Revise | The work belongs to a plan that is not completed | Add tasks, or change tasks that are not done, without renumbering |
| Insert | It is needed before a plan that has not started | New file `phase-<p>a-<name>.md` with IDs `TASK-M<m>-P<p>A-<nn>`, placed in the milestone README's execution order; update later dependencies |
| Append | Nothing existing depends on it | New phase after the last one |

- A completed plan is read-only: a change to it becomes a new plan.
- In a plan in progress, done tasks stay as they are.
- A plan is never inserted before one that is completed or in progress.

## After approval

1. Remove the `[draft]` markers (keep `[withdrawn]`) and commit the requirement files: `docs(requirements): <what changed> [TASK-REQ-<short-name>]`.
2. Take that commit's short hash and set this line in the header of each plan changed or created: `> Requirements baseline: <hash>`.
3. Commit the plans: `docs(planning): <what changed> [TASK-M<m>-P<p>-PLAN]`.

Follow the commit rules in `CLAUDE.md`. Do not push.
