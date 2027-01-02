# Plan: `wiki-harness`, a team plugin for this project

**Status:** built on `feat/wiki-harness-plugin`, command trials pending (§13) · **Date:** 2027-01-02 · **Based on:** `main` at `67285ad`, Claude Code 2.1.317

| Section | Contents |
|---|---|
| 1–3 | Summary, your decisions, what exists today |
| 4 | Files, and what each script is |
| 5 | Shared definitions: IDs, draft and approval, plan status |
| 6 | Script specifications |
| 7 | Skill specifications (the four commands) |
| 8 | Agents, hooks, manifests, constitution |
| 9 | Tasks |
| 10–12 | Install, risks, done when |
| Appendix | Proposed requirements for the first run |

## 1. Summary

One plugin, `wiki-harness`, gives every teammate the same four commands, two agents and test gates. It lives in this repository.

| You type | What happens |
|---|---|
| `/requirement [new PDF]` | Analyses the PDF against `Project topics.pdf`, the requirements and the plans, drafts requirement and plan changes, reports them and asks for your approval |
| `/make-plan [goal, phase or requirement file]` | Revises not-started plans or writes new ones for approved requirements |
| `/implement <phase or tasks>` | Updates `main`, makes or rebases the branch, checks the plan, then runs dev-agents |
| `/report <overall, phase or subphase>` | Writes reports in the existing style, checked against code and a real test run |

A **skill** is a markdown file of instructions that Claude follows. A **script** is a Python program that does one repeatable job and returns the same answer every time. A **hook** runs a script automatically at a fixed moment, and can block an action.

## 2. Decisions

All five were approved as recommended on 2027-01-02.

| # | Question | Decision (as recommended) | Why | Status |
|---|---|---|---|---|
| Q1 | Where do the constitution and rules live? | In the repo: `CLAUDE.md` and `.claude/rules/`. Agents, skills and hooks go in the plugin | A plugin cannot load them. In git they reach everyone who clones | Approved |
| Q2 | Which server do teammates install from? | `fsoft` (GitLab) | The teammates' branches are there | Approved |
| Q3 | Block code commits on `main`? | Yes for code, no for documents | You want a branch per implementation, but planning and report commits go straight to `main` today | Approved |
| Q4 | May dev-agents work in parallel? | Not in version 1 | Two agents in one folder would see each other's half-finished code | Approved |
| Q5 | Main project topic? | Enterprise Knowledge first, Document Assessment second | Your compliance assessment reached the same conclusion | Approved |

## 3. What exists today

| Area | Found | Consequence |
|---|---|---|
| Agents | `architecture-agent`, `dev-agent` in `.claude/agents/` | Move to the plugin and extend |
| Constitution | `CLAUDE.md` fixes the co-author line to "Sonnet 4.6", but commits name several models | Change to "the model that did the work" |
| Commit rules in practice | Of the last 400 commits, 179 have no `[TASK-…]` tag and 57 have a subject over 72 characters | A hook is justified |
| Tests | Backend 116, AI 290, integration 12 passed plus 1 expected failure; about 59 s in sequence | Fast enough to run at commit |
| Python | One virtual environment, `AI-Harness/.venv`, for all three suites | Scripts look for it there |
| Flaky tests | The [M1 report](../../../reports/Milestone1-report.md) records 2 failing runs in 14 | The gate retries a failed suite once |
| M1 reports | Some subphases have no report of their own (3.1, 5.1, 5.4, 1A.1); many task IDs appear in no report; Phase 2 has three commits for nine tasks; Phase 6's overall report has no status table | Neither a text match nor commit tags show what is done. Read the overall report's status table (§5.3) |
| M2 plans | 75 tasks, none started; no commit carries a numbered `TASK-M2-P…` tag | Every M2 plan is *not started* |
| Remotes | `origin` (GitHub) and `fsoft` (GitLab), with teammates' branches | `/implement` follows the upstream of `main` |
| Git hooks | Git LFS uses four | Do not change `core.hooksPath` |

## 4. Files

```
Wiki-AI-Server/
├── CLAUDE.md                          constitution (revised)
├── .claude/
│   ├── settings.json                  registers the marketplace, enables the plugin
│   ├── test-baseline.json             lowest allowed passed counts
│   └── rules/                         planning.md, reports.md, python-services.md
├── .claude-plugin/marketplace.json    makes this repo a marketplace: "wiki-ai-team"
└── plugins/wiki-harness/
    ├── .claude-plugin/plugin.json
    ├── README.md                      install and use, one page
    ├── .gitattributes                 *.sh text eol=lf
    ├── agents/                        architecture-agent.md, dev-agent.md
    ├── skills/
    │   ├── requirement/               SKILL.md, requirement-template.md, report-template.md
    │   ├── make-plan/                 SKILL.md, phase-template.md
    │   ├── implement/                 SKILL.md
    │   └── report/                    SKILL.md, overall-template.md, subphase-template.md
    ├── hooks/hooks.json
    ├── scripts/                       py.sh and the Python files below
    └── tests/                         conftest.py and one test_*.py per script
```

| Script | What it is for | Run by |
|---|---|---|
| `py.sh` | Finds the right Python and runs one of the scripts below | Hooks and skills |
| `common.py` | Shared code: run git, find the repo root, read requirements and plans | The other scripts |
| `req_status.py` | Answers "which requirements changed, which have a plan, and how far is that plan" | `/requirement`, `/make-plan`, `/implement` |
| `sync_main.py` | Before implementation: updates `main` from the server and puts your feature branch on top of it | `/implement` |
| `plan_drift.py` | Lists files a plan names that changed after the plan was written | `/implement` |
| `commit_gate.py` | Refuses a commit with a bad message, on the wrong branch or with failing tests | Commit hook, `/implement` |
| `task_gate.py` | Stops a dev-agent from finishing with uncommitted code | Agent-stop hook |
| `doc_lint.py` | Checks plans, requirements and reports for broken links and missing fields | Edit hook, `/make-plan` |

Scripts use only the Python standard library.

## 5. Shared definitions

### 5.1 IDs

| Item | Format | Found by |
|---|---|---|
| Milestone requirement | `M2-R4.5` | A table row whose first cell is the ID |
| Level-2 requirement | `AI-13`, `BE-05`, `FE-02.1`, `CORE-01` | A heading that starts with the ID |
| Task | `TASK-M2-P4-05`; an inserted phase is `TASK-M2-P3A-01` | A `### TASK-…` or `#### TASK-…` heading in a phase file |
| Link from plan to requirement | `- **Traces:** M2-R2.1, M2-R2.2` under a task | Every ID is written out; no ranges |

ID matching is exact: `M2-R1.1` must not match `M2-R1.10`.

### 5.2 Draft and approval

- A new or changed requirement carries `[draft]` after its ID: `| M2-R4.9 [draft] | … |`. A withdrawn one carries `[withdrawn]`.
- A requirement without a marker is **approved**. All existing rows are therefore approved.
- On "approve": remove the markers and commit the requirement files. Then write that commit's hash into the header of each plan changed or created, and commit the plans:
  `> Requirements baseline: a1b2c3d`
- The baseline is the requirement version a plan was written against. Comparing it with today's text shows requirements that changed after planning, even when the ID did not.
- A plan without a baseline line (all current M2 plans) uses its last commit instead.

### 5.3 Plan status

Derived on each run. There is no status file. A plan is one phase file, identified by milestone `m` and phase `p`. Status is decided **per task**, then summed up for the plan.

**Where a task's status comes from**, first source that answers:

| Order | Source | Gives |
|---|---|---|
| 1 | The status table in the phase's overall report: "Subphases and Implementation Status" (Phase 0: "Completion Checklist") | Done or not done, per subphase and its tasks. It covers subphases that have no report of their own |
| 2 | `reports/Milestone<m>-report.md` | Done, for tasks no table lists (all of M1 Phase 6) |
| 3 | A subphase report, or a commit tagged with the task ID | Evidence only: the task is *unknown* until the report is read |
| 4 | None of the above | Not done |

A missing report or commit never proves that a task is not done when an overall report exists. Such a task is *unknown*, not *not done*.

| Plan status | When |
|---|---|
| Completed | Every task is done |
| In progress | Some tasks are done, or source 3 has evidence |
| Not started | No overall report, subphase report or tagged commit |
| Unknown | An overall report exists but its status cannot be read. Claude reads the whole report, and asks you if it is still unclear |

- Open items in a report (a manual check not run, a flaky test) do not change "Done". They are listed in the command's output.
- The task number is required: planning commits such as `[TASK-M2-P7-PLAN]` do not count.
- M2 and later reports start with `M<m>-`, so an M1 `Phase1…` report is never read as M2 Phase 1.

| Status | What `/requirement` and `/make-plan` may do |
|---|---|
| Completed | Read only. A change becomes a new plan |
| In progress | Change or add tasks that are not done. Done tasks stay as they are |
| Not started | Revise freely |

## 6. Script specifications

All scripts run from any folder inside the repo. Exit code `0` means success, `1` means "stop, the user must act", `2` means wrong usage or unreadable input. Errors go to stderr.

### 6.1 `py.sh`

```sh
#!/bin/sh
# usage: py.sh <script.py> [args...]
root=$(git rev-parse --show-toplevel) || exit 2
script="$(dirname "$0")/$1"
shift
export PYTHONUTF8=1   # Windows defaults to cp1252, which crashes on these documents
for p in "$root/AI-Harness/.venv/Scripts/python.exe" "$root/AI-Harness/.venv/bin/python"; do
  [ -x "$p" ] && exec "$p" "$script" "$@"
done
echo "wiki-harness: create AI-Harness/.venv first (see AI-Harness/README.md)" >&2
exit 2
```

Commit the file with the executable bit (`git update-index --chmod=+x`).

**Windows requirements.** Git for Windows and `AI-Harness/.venv` must be installed. Skills must run `py.sh` with the **Bash tool**, never PowerShell: there, `.sh` files do not run as programs and `bash` means WSL. Each `SKILL.md` says so.

### 6.2 `common.py`

| Function | Returns |
|---|---|
| `repo_root()` | Path of the repository |
| `git(*args)` | stdout text; raises with stderr on failure |
| `read_requirements(rev=None)` | `{id: {file, line, text, draft, withdrawn}}` from `AI-Harness/docs/requirements/*.md`, at a commit or from the working tree |
| `read_plans()` | One record per phase file in `milestone_*/`: `{file, milestone, phase, baseline, tasks: [{id, traces, files, done}]}` |
| `read_status_table(report)` | `{task id: done \| not-done}` plus the table's text. See below |
| `plan_status(plan)` | `(status, per-task status, evidence)` per §5.3 |

**Reading a status table.** Existing M1 tables differ, so:

- Find columns by header name: `Tasks`, `Status`. Their order differs between Phase 1–3 and Phase 4–5.
- Expand short task lists: `P1A-12–15`, `TASK-M1-P4-01 to 09`, `P4-15, 16, 20`, `P5-01, 02`.
- A status that starts with `✅` or `Done` is done. `Partial`, `⏳`, `❌` or `Not started` is not done.
- Anything it cannot read becomes *unknown*, with the row's text, for Claude to judge. The script never guesses.

Always read and print UTF-8. The Windows console default (cp1252) fails on these documents.

### 6.3 `req_status.py`, the lookup tool

It replaces ad-hoc grep and diff by the AI. It only reads.

| Command | Answers | How |
|---|---|---|
| `changed [--since REV]` | Which requirements were added, changed or withdrawn since a commit (default `HEAD`) | Parse requirements at `REV` and in the working tree; compare text per ID |
| `status [ID…]` | Which plan and tasks cover each ID, and their status | Match IDs against `Traces:` lines, then `plan_status` |
| `uncovered [FILE]` | Approved requirements with no plan | Approved IDs minus all traced IDs. Without `FILE`, milestone IDs (`M<n>-R…`) only |
| `stale` | Planned requirements whose text changed after planning | Compare each traced requirement at the plan's baseline with today's |
| `plans [--status S]` | Every plan with status and evidence | `read_plans` + `plan_status` |

Output is JSON. Example:

```json
$ py.sh req_status.py status M2-R4.5
[{"id": "M2-R4.5", "approved": true,
  "plans": [{"file": "milestone_2/phase-4-user-limits-and-usage.md",
             "status": "not-started", "evidence": [],
             "tasks": [{"id": "TASK-M2-P4-05", "state": "not-done", "source": null}]}]}]
```

An unknown ID returns `"error": "unknown requirement"` and exit `2`.

### 6.4 `sync_main.py`

**Why it exists:** before code is written, your branch must start from the newest `main`, including teammates' merged work. This script does the git steps the same way every time and stops at anything risky.

`py.sh sync_main.py --branch feat/m2-p4-usage`

| Step | Git action | Stops when |
|---|---|---|
| 1 | `git status --porcelain` | Any change or untracked file. Lists them |
| 2 | Find the upstream of `main`, then `git fetch <remote>` | Fetch fails (offline, no login) |
| 3 | Move local `main` forward only | Local `main` has commits the server does not have, and the reverse |
| 4 | Create the branch from `main`, or switch to it and `git rebase main` | Conflict: run `git rebase --abort`, list the files |
| 5 | Print JSON `{status, branch, base, new_commits, conflicts, pushed}` | |

`status` is `ok`, `dirty`, `diverged`, `conflict` or `fetch-failed`; anything but `ok` exits `1`. The script never pushes, stashes, resets or forces. `pushed: true` means a later push needs `--force-with-lease`, which `/implement` asks you about.

### 6.5 `plan_drift.py`

**Why it exists:** a plan written last week may name files that a teammate has since changed.

`py.sh plan_drift.py <plan file>`

1. Take the base commit from the plan's `Requirements baseline` line, else the plan's last commit.
2. Collect the backticked paths in every `Files:` line. Plan paths are relative to `AI-Harness/`.
3. For each path: `git log --oneline <base>..HEAD -- <path>`.
4. Print JSON `{base, changed: [{path, commits, tasks}], missing: [...]}`. `missing` is a path the plan says to modify that does not exist.

Exit `0` always when the input is readable; drift is information, not a failure.

### 6.6 `commit_gate.py`

Two modes: `--hook` (reads the hook's JSON from stdin) and `--run` (only runs the suites, for `/implement`'s starting check).

**Hook mode**

1. Read `tool_input.command`. If it does not run `git commit`, exit `0`. Handle `git -C x commit` and `a && git commit`.
2. Read the message from `-m` (repeatable), `-F file`, a bash heredoc or a PowerShell here-string. If it cannot be read (editor, `--no-edit`), answer `ask`.
3. Check the subject: `^(feat|fix|refactor|test|docs|chore|perf)(\([\w.-]+\))?: .+ \[TASK-[A-Z0-9-]+\]$`, at most 72 characters, no period before the tag. Merge and revert commits are exempt.
4. Find the files to be committed. If the command also runs `git add` or uses `-a`, nothing is staged yet when the hook runs, so take staged, unstaged and untracked files together.
5. **Code** means a non-`.md` file under `AI-Harness/{AI,backend,integration_tests,frontend}/` or `plugins/`. No code: allow.
6. Code on `main`: deny.
7. Run the suites in parallel, each from its own folder: `python -m pytest -q -p no:cacheprovider`. Retry a failed suite once and name the flaky test. For `plugins/` changes, also run `plugins/wiki-harness/tests`.
8. Read `N passed` for each suite. Fewer than `.claude/test-baseline.json`: deny.
9. Frontend changed: `npm run build` in `AI-Harness/frontend/lvl2`. Failure: deny.
10. `feat` or `fix` with Python source but no `test_*.py`: ask.
11. Baseline numbers lowered: ask.

**Cache:** after a green run, store a hash of the code folders' contents in `.git/wiki-harness/passed.json`. The same hash skips step 7.

**Output**, printed on stdout with exit `0`:

```json
{"hookSpecificOutput": {"hookEventName": "PreToolUse",
  "permissionDecision": "deny",
  "permissionDecisionReason": "AI suite: 289 passed, baseline is 290. Failed: test_x"}}
```

Any unexpected error exits `2`, which blocks the commit.

### 6.7 `task_gate.py`

Reads the `SubagentStop` JSON. If `stop_hook_active` is true, exit `0` (this prevents a loop). If code files are uncommitted, print `{"decision": "block", "reason": "Commit or report these files: …"}`. Otherwise exit `0`.

### 6.8 `doc_lint.py`

`py.sh doc_lint.py <file…>` or `--hook` (takes `tool_input.file_path`; other files are ignored).

| Rule | Applies to | Finds |
|---|---|---|
| L1 | Plans, requirements, reports | A relative link whose file does not exist |
| L2 | Plans, requirements | A mention of `milestone_2_backup`, `backend-backup`, `manvt` or `AI_lvl1` |
| L3 | Phase files | A task without Traces, Objective, Files, Tests, Changes, Verify or Commit |
| L4 | Phase files | A traced ID that no requirement file defines |
| L5 | Phase files | A duplicate task ID |
| L6 | Requirement files | A duplicate requirement ID |
| L7 | M2 and later overall reports | No status table in the §7.4 format, or a task of the plan missing from it |

Command mode prints `file:line rule message` and exits `1` on findings. Hook mode returns them as `{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "…"}}`, so Claude fixes them. Before release, run it on all M1 and M2 plans and relax any rule that reports a false alarm.

## 7. Skill specifications

Common to all four: `disable-model-invocation: true` (only you can start them), `$ARGUMENTS` holds what you typed, and scripts are called as `"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh" <script>.py`.

### 7.1 `/requirement [new PDF]`

```yaml
---
name: requirement
description: Analyse a new source PDF against Project topics.pdf and update requirements and plans.
argument-hint: "[new PDF file name]"
disable-model-invocation: true
model: claude-sonnet-5-6
effort: high
---
```

The model and effort last for the turn that runs the command, so analysis and drafting happen in that turn.

**Inputs**, in `AI-Harness/docs/`:

| Input | Path |
|---|---|
| Base reference, **always read** | `planning/AI_lvl2/milestone_2/lvl2_course_materials/Project topics.pdf` |
| New PDF | Same folder, found by the name you give |
| Requirements | `requirements/` |
| Plans and reports | `planning/AI_lvl2/milestone_1/`, `milestone_2/`, `reports/` |

**The code is not read.** A completed plan describes the code base. Other plans describe intended work. Source folders, tests, `milestone_2_backup` and `AI_lvl1` are not opened.

**Instructions in `SKILL.md`**

1. Read both PDFs (20 pages per read). Stop if one cannot be found or read. With no argument, use the base reference alone.
2. Run `req_status.py changed` (stop and ask if unapproved drafts remain) and `req_status.py plans`. For each related plan with an overall report, read its status section; for *unknown* tasks, read the whole report.
3. Compare each item in the PDFs with requirements and plans. Mark it *completed*, *in progress*, *planned*, *partial* or *missing*, with requirement ID, task ID and PDF page.
4. Edit the requirement files. Keep IDs. Mark changed and new rows `[draft]`, withdrawn ones `[withdrawn]`. A wholly new milestone goes in a new file, `requirements/<n>. requirements_M<m>_<name>.md`, from `requirement-template.md`.
5. Run `req_status.py changed` and `status <changed IDs>`. This is the change list for the report.
6. Propose the tech stack: library, the lesson that teaches it, the plan that already uses it, and the simplest alternative.
7. Draft plan changes (table below) and run `doc_lint.py` on them.
8. Write `requirements/analysis/<date>-<pdf name>.md` from `report-template.md` and show it.
9. **Stop.** Commit nothing until the user approves. Then follow §5.2.

| Plan change | When | How |
|---|---|---|
| Revise | The work belongs to a plan that is not completed | Add tasks or change tasks that are not done, without renumbering |
| Insert | Needed before a plan that has not started | New file `phase-<p>a-….md`, placed in the milestone README's execution order; update later dependencies |
| Append | Nothing existing depends on it | New phase after the last one |

A plan is never inserted before one that is completed or in progress.

**Report**, always with these three tables ("None" if empty), then conflicts:

| Table | Columns |
|---|---|
| Changed requirements | ID, file, before, after, what changed, source (PDF and page) |
| Newly suggested requirements | ID, requirement, acceptance criteria, why, source, priority |
| Plan changes | Revise, Insert or Append; plan file; current status; position; requirement IDs; tasks; effort; dependencies |

### 7.2 `/make-plan [goal | phase | requirement file]`

```yaml
---
name: make-plan
description: Revise not-started plans or write new ones for approved requirements.
argument-hint: "[goal, phase or requirement file]"
disable-model-invocation: true
---
```

| You give | What is planned |
|---|---|
| Nothing | `req_status.py uncovered` plus `stale` |
| A goal or phase, such as `P3` | The same, limited to it |
| A requirement file | `uncovered <file>` plus `stale` |

| Status of the related plan | Action |
|---|---|
| Not started | Revise it |
| In progress | Append a new plan after it; list the overlap as a conflict |
| Completed | New plan, inserted or appended per §7.1 |
| No related plan | Insert or append |

A task that depends on a done or in-progress task is marked *draft: check dependency*.

**Instructions in `SKILL.md`**

1. Select requirements as above. Refuse `[draft]` ones and say why.
2. Read the related plans, their reports and the cross-phase contracts in the milestone README. Read code only for those contracts, never to decide what is done.
3. Write the phase file from `phase-template.md`.
4. Update the milestone README: goals table, execution order, contracts and traceability matrix.
5. Run `doc_lint.py`, then stop for approval. On approval, write the baseline line and commit.

**`phase-template.md`**, matching the M2 plans:

```markdown
# Phase <p> — <name> (Milestone <m>)
> Requirements: <IDs> · Depends on: <phases> · Effort: <S|M|L>
> Requirements baseline: <commit>
## 1. Introduction        (what changes and why, inputs, outputs)
## 2. Plan                (from → to table, design sections)
## 3. Data path           (with an SVG)
## 4. Tasks               (subphases A, B, …)
### TASK-M<m>-P<p>-<nn> — <title>
- **Traces:**  - **Objective:**  - **Files:**  - **Tests:**  - **Changes:**  - **Verify:**  - **Commit:**
## 5. Manual verification (web app and console logs only)
## 6. Done when
## 7. Risks and open questions
```

### 7.3 `/implement <phase or task range>`

```
sync main ─► branch / rebase ─► baseline tests ─► drift check ─► architecture-agent: check
                                                                        │
                                    plan still valid ◄──────────────────┴──► plan must change
                                            │                                      │
                                            ▼                     revise plan ─► you approve
                        architecture-agent: deliver ◄──────────────────────────────┘
                                            │
                       dev-agent per task: test fails ─► code ─► gate ─► commit
                                            │
                       sync again ─► full run ─► summary ─► you approve the push
```

**Instructions in `SKILL.md`** (`argument-hint: "<phase or task range>"`)

1. Find the plan. Refuse if it is completed, has draft requirements, or `req_status.py stale` lists one of its requirements.
2. `sync_main.py --branch feat/m<m>-p<p>-<slug>`. Stop on anything but `ok`; give conflicts to the architecture agent.
3. `commit_gate.py --run`. A failure means the problem is already on `main`; stop.
4. `plan_drift.py <plan>`.
5. Start `architecture-agent` in **check** mode with the drift output. If the plan must change, show the change and wait.
6. Start `architecture-agent` in **deliver** mode with the task list. Done tasks are skipped.
7. Run `sync_main.py` again, then `commit_gate.py --run`.
8. Summarise, then ask before pushing. Never force-push without asking.

### 7.4 `/report <overall | phase | subphase>`

`argument-hint: "<overall, phase or subphase>"`

1. Write a short report plan (deliverables, diagrams, content rules), as done for Phases 4 and 5.
2. Run the tests and keep the real output.
3. Write from the template:

| Report | File name | Sections |
|---|---|---|
| Phase overall | `M<m>-Phase<p>_Overall_report.md` | Objective, deliverables, what it does not do, concepts, architecture diagrams, subphases and status, principles, limitations, test summary, "done when", outputs for later phases, commits |
| Subphase | `M<m>-Phase<p>_<n>_<name>_report.md` | Tasks covered, high-level design (linked to the overall report), expected output, limitations, detailed design (tests first), code breakdown, test coverage, integration, commits |
| Milestone | `Milestone<m>-report.md` | System design, core features, AI technology table, limitations, suggested features, bugs |

4. Have a separate agent check each claim against the code before you see the report.

Every M2 and later overall report has this table, with one row per subphase, including those without their own report. It is what §5.3 reads:

```markdown
## Subphases and Implementation Status
| Subphase | Tasks | Status | Report |
|---|---|---|---|
| 4.1 Ledger | TASK-M2-P4-01, TASK-M2-P4-02 | Done | [subphase report](…) |
| 4.2 Limits | TASK-M2-P4-03 | Partial | this report |
```

Task IDs are written in full. Status is `Done`, `Partial` or `Not started`. A `Partial` row names the done tasks in the text below the table. An overall report may therefore be written before the phase is finished.

## 8. Agents, hooks, manifests, constitution

### 8.1 Agents

Move both files to `plugins/wiki-harness/agents/` and delete the originals. Claude Code then names them `wiki-harness:architecture-agent` and `wiki-harness:dev-agent`. Plugin agents ignore `hooks`, `mcpServers` and `permissionMode`; neither file uses them.

**`architecture-agent`**: replace the "Workflow" section with three modes.

| Mode | Input | Does | Returns | May start dev-agents |
|---|---|---|---|---|
| plan | A request | Today's behaviour: research and plan | Plan in the phase format | No |
| check | Plan file, drift output, conflicts | Reads the named files and judges each task | `valid`, or the proposed task changes | No |
| deliver | Approved task list | Starts one dev-agent at a time, waits, then runs the suites | Task, commit and test results | Yes |

**`dev-agent`**: change workflow steps 2–4 to: write the tests; run them and show them failing; implement; run them and show them passing. The report includes both runs. Replace the model name in the co-author line with "the model that did the work".

### 8.2 `hooks/hooks.json`

```json
{
  "hooks": {
    "PreToolUse": [{
      "matcher": "Bash|PowerShell",
      "hooks": [
        {"type": "command", "if": "Bash(git *)", "timeout": 300, "onFailure": "block",
         "command": "\"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh\" commit_gate.py --hook"},
        {"type": "command", "if": "PowerShell(git *)", "timeout": 300, "onFailure": "block",
         "command": "\"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh\" commit_gate.py --hook"}
      ]
    }],
    "SubagentStop": [{
      "matcher": "^(wiki-harness:)?dev-agent$",
      "hooks": [{"type": "command", "timeout": 60,
        "command": "\"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh\" task_gate.py"}]
    }],
    "PostToolUse": [{
      "matcher": "Edit|Write",
      "hooks": [{"type": "command", "timeout": 60,
        "command": "\"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh\" doc_lint.py --hook"}]
    }]
  }
}
```

Hooks need Git Bash on Windows. `onFailure` needs Claude Code 2.1.295 or later.

### 8.3 Manifests and settings

`plugins/wiki-harness/.claude-plugin/plugin.json`:

```json
{"name": "wiki-harness", "description": "Team commands, agents and test gates for Wiki AI Server"}
```

`.claude-plugin/marketplace.json`:

```json
{"name": "wiki-ai-team", "owner": {"name": "Wiki AI team"},
 "plugins": [{"name": "wiki-harness", "source": "./plugins/wiki-harness",
              "description": "Team commands, agents and test gates"}]}
```

`.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {"wiki-ai-team": {"source": {"source": "git",
    "url": "https://git.fsoft-academy.edu.vn/ai-program/ai-application-engineer/workshop-hackathon-2.0/e3l2_kis_aiwikipage.git"}}},
  "enabledPlugins": {"wiki-harness@wiki-ai-team": true}
}
```

`.claude/test-baseline.json`:

```json
{"backend": 116, "AI": 290, "integration_tests": 12}
```

### 8.4 Constitution and rules

`CLAUDE.md` stays short: project overview; commit rules (co-author is the model that did the work); one branch per implementation; all tests pass before a code commit; the four commands.

| Rules file | Loaded for (`paths:` in its frontmatter) | Rules |
|---|---|---|
| `planning.md` | `AI-Harness/docs/planning/**`, `AI-Harness/docs/requirements/**` | Build on current code and completed plans. Never cite `milestone_2_backup`, `backend-backup`, `manvt` or `AI_lvl1`. Use libraries the course teaches, or flag the exception. Every task traces to a requirement. Manual tests use the web app and console logs. `/requirement` reads no code |
| `reports.md` | `AI-Harness/docs/reports/**`, `AI-Harness/docs/assets/**` | Check every claim and number against code and a real run. State limits. Link the overall report instead of repeating it. No "business decision" section |
| `python-services.md` | `AI-Harness/{AI,backend,integration_tests}/**` | The backend never imports AI packages. Tests run offline with fakes; real-model tests are marked `live`. Keys only in `AI-Harness/.env` |

## 9. Tasks

Work runs in order on branch `feat/wiki-harness-plugin`. In script tasks, tests are written first, in `plugins/wiki-harness/tests/`, and run with `AI-Harness/.venv`'s `pytest`. Tests use temporary git repositories, never this one. Every commit subject ends with its task tag.

| Task | Depends on | Objective | Files | Tests | Done when | Commit subject |
|---|---|---|---|---|---|---|
| **A: Package** | | | | | | |
| TASK-PLUGIN-01 | — | Empty valid plugin and marketplace | §8.3 manifests, `README.md`, `.gitattributes` | — | `claude plugin validate` passes for both | `chore(plugin): scaffold plugin and marketplace` |
| TASK-PLUGIN-02 | 01 | Move both agents | `agents/`, delete `.claude/agents/` | — | Both listed once, as `wiki-harness:…` | `refactor(plugin): move agents into the plugin` |
| **B: Hooks** | | | | | | |
| TASK-PLUGIN-03 | 01 | Gate: message, branch, suites | `py.sh`, `common.py` (`repo_root`, `git`), `commit_gate.py` §6.6 steps 1–8 and cache, `hooks.json`, `test-baseline.json` | Each message form; bad subject; code on `main`; docs only; `git add && git commit`; low count; flaky retry; no `.venv` | A bad commit is blocked in a real session and in a subagent | `feat(plugin): gate commits on baseline tests` |
| TASK-PLUGIN-04 | 03 | Gate: steps 9–11 | `commit_gate.py` | Broken build → deny; no test → ask; lowered baseline → ask | Same | `feat(plugin): check build, tests and baseline` |
| TASK-PLUGIN-05 | 03 | Task gate | `task_gate.py`, `hooks.json` | Dirty → block; clean → pass; `stop_hook_active` → pass | A dev-agent cannot finish dirty | `feat(plugin): keep dev-agent until committed` |
| TASK-PLUGIN-06 | 03 | Document check | `doc_lint.py`, `hooks.json` | One failing and one passing sample per rule | No false alarm on M1 and M2 plans | `feat(plugin): lint plans and requirements` |
| **C: Constitution** | | | | | | |
| TASK-PLUGIN-07 | — | Revise constitution | `CLAUDE.md` | — | You approve the wording | `docs(rules): revise the project constitution` |
| TASK-PLUGIN-08 | 07 | Path rules | `.claude/rules/*.md` | — | Each loads when a matching file is read | `docs(rules): add planning and report rules` |
| **D: Workflows** | | | | | | |
| TASK-PLUGIN-09A | 03 | Lookup tool | `common.py` (readers, `plan_status`), `req_status.py` §6.3 | `M2-R1.1` does not match `M2-R1.10`; added, changed, withdrawn; each status; planning tag ignored; both column orders; each short task form; subphase without its own report; unreadable row → unknown; M1 Phase 6 completed by milestone report; stale after text change; UTF-8 | On this repo: M1 plans completed (any *unknown* task is listed with its reason), all M2 not started | `feat(plugin): add requirement status lookup` |
| TASK-PLUGIN-09B | 09A, 06 | `/requirement` | `skills/requirement/` | — | Trial with one course PDF: Sonnet 5.6, high effort, no source file opened, no completed plan edited, three tables | `feat(plugin): add requirement workflow` |
| TASK-PLUGIN-10 | 09A, 06 | `/make-plan` | `skills/make-plan/` | — | Refuses a draft; no argument finds uncovered and stale; plan passes `doc_lint.py` | `feat(plugin): add planning workflow` |
| TASK-PLUGIN-11A | 03 | Branch sync | `sync_main.py` §6.4 | Dirty; diverged; new branch; clean rebase; conflict is aborted; nothing pushed | All pass | `feat(plugin): add branch sync` |
| TASK-PLUGIN-11B | 09A | Plan drift | `plan_drift.py` §6.5 | Changed, unchanged, missing path; with and without baseline | All pass | `feat(plugin): report plan drift` |
| TASK-PLUGIN-12 | 02, 10, 11A, 11B | `/implement` and agent modes | `skills/implement/`, `agents/` | — | One small real task delivered; forced conflict handled | `feat(plugin): add implementation workflow` |
| TASK-PLUGIN-13 | 09A | `/report` | `skills/report/` | — | Trial report compared with `Phase5_Overall_report.md` | `feat(plugin): add report workflow` |
| **E: Share** | | | | | | |
| TASK-PLUGIN-14 | all | Enable for the team | `.claude/settings.json`, `README.md` | — | A teammate installs from a fresh clone | `chore(plugin): enable the plugin for the team` |
| TASK-PLUGIN-15 | 14 | Remove old prompts | `.claude/prompts/*`, link in the M1 README | — | No broken links | `chore(plugin): remove superseded prompts` |

**If you want value sooner,** do A, B and C first. The test gate works without the workflows.

## 10. How a teammate installs it

After TASK-PLUGIN-14:

```bash
claude plugin marketplace add https://git.fsoft-academy.edu.vn/ai-program/ai-application-engineer/workshop-hackathon-2.0/e3l2_kis_aiwikipage.git --sparse .claude-plugin plugins
claude plugin install wiki-harness@wiki-ai-team --scope project
```

- `.claude/settings.json` registers the marketplace when a teammate trusts the folder. They still run the install line once.
- Git must already have saved their GitLab login.
- `--sparse` avoids a second full copy. The settings entry has no such option. Not tested against GitLab.
- Updates are not automatic: `claude plugin marketplace update wiki-ai-team`, then `claude plugin update wiki-harness@wiki-ai-team --scope project`.

## 11. Risks and limits

| Risk | Mitigation |
|---|---|
| Hooks only run inside Claude Code; a commit from a normal terminal is not checked | Needs CI, which neither server has |
| Work done without a task tag looks *not started* | The commit gate requires tags; teammates' branches made without the plugin may not have them |
| A status table that is wrong or out of date gives a wrong status | `/report` checks it against the code; lint rule L7 checks that every task is listed |
| The 18–38 s wait per code commit | Skipped for documents and unchanged code |
| A flaky test blocks a good commit | One retry; fix it in G1 |
| Plugin code runs with each teammate's permissions | Review changes to `plugins/` and `.claude/` |
| Commands produce weaker documents than your prompts | Each has a trial run you judge |

An earlier prototype of the gate, in a throwaway clone, confirmed that the plugin validates, installs from a local folder, that `/requirement` starts the plugin skill, and that the hook blocks a commit, also inside a subagent. Its code is not in this repository; the tasks above write it again. The other formats here were checked against the Claude Code documentation, not run.

## 12. Done when

- A teammate can clone, install and run all four commands.
- A commit that breaks a test, lowers the baseline or lacks a task tag is stopped.
- One goal has gone through the full path: requirement, plan, implementation and report.

## Appendix: proposed requirements for the first run

A proposal from rows 4 and 10 of [Project topics.pdf](lvl2_course_materials/Project%20topics.pdf). It uses your compliance assessment, which found 0 of 35 Enterprise Knowledge items and 1 of 34 Document Assessment items fully met. I confirmed defects D1 and D2 in the code; the other findings are taken from that assessment. IDs such as EK14 and S3 refer to it.

| # | Goal | Key requirements | Tech stack | Covers | Order |
|---|---|---|---|---|---|
| G1 | **Trustworthy knowledge** | Deleting a file or user removes its vectors; replaced content is no longer answered; citations open the source; decision history is kept | Existing code only | D1, D2, D4, D5, D8; EK14, EK15, EK25 | **Before M2** |
| G2 | **Measured quality** | 30-question set; faithfulness, relevance and context precision; results stored per run; regression tests | `ragas` 0.3, `deepeval` | S1, S7, EK12, DA12 | **Before M2 Goal 3** |
| G3 | **Structured, cited answers** | Policy, clause and owner fields; an answer without a valid citation is rejected in code; sample corpus | Pydantic, LangChain structured output | EK1, EK4, EK15 | After M2 Goal 1 |
| G4 | **Better retrieval** | Hybrid search, reranking, query rewriting, routing by question type, one bounded retry | LangGraph `StateGraph`, existing Chroma and BM25 | S3, EK3, EK7, EK8, EK11, DA3 | After G2 |
| G5 | **Office files and images** | PPTX, XLSX and scanned images; `.txt` works or is refused | `unstructured` (installed) or Docling | D6, EK2 | After G3 |
| G6 | **Rubric scoring** | Compile a rubric into a checklist a person approves; numeric scores with paragraph IDs and quotes; variance and bias checks | M2 Goal 7's `ReviewType` and graph | DA1–DA9, DA12, DA15–DA18 | Extends M2 Goal 7 |
| G7 | **Oversight and governance** | A person approves tax and legal interpretations; PII removed from logs; governance report | LangGraph `interrupt`, M2 audit log, `langfuse` | S7–S10, EK16–EK19 | After M2 Goals 2 and 4 |
| G8 | **Memory** | Follow-up questions work; long-term preferences | M2 session store, SQLite | S5, EK10, DA11 | After M2 Goal 1 |
| G9 | **Autonomy (stretch)** | Agents as separate services; folder scan and digests; batch grading with sign-off | `a2a-sdk`, `deepagents` | EK20–EK24, DA19–DA24 | Last |
| G10 | **Connectors (stretch)** | Incremental indexing from a folder, then Drive, OneDrive or S3 | MCP servers through the LangChain adapter | EK5, EK6, EK9 | Last |

**Points to settle when you approve these:**

- **G6 conflicts with M2-R7.17**, which forbids a rating field in the review report. I suggest keeping the ban for ASPICE and allowing scores only for rubric review types.
- **New packages are not proven here.** `ragas`, `deepeval`, `langfuse`, `deepagents` and `a2a-sdk` are not installed. The first task of each goal should check them against Python 3.12 and LangChain 1.7.
- **No lesson names a PII library.** I would use simple patterns in code.
- **To make room,** the assessment suggests dropping most of M2 Goal 6 but keeping P6-01 and P6-12. M2 Goal 7B depends on P6-06, so it would need rework.

## 13. Implementation notes

All tasks in §9 are built. The plugin has 128 offline tests; the project suites are unchanged.

**Differences from the text above**

| Area | Built | Why |
|---|---|---|
| `py.sh` | Falls back to any Python 3 | Without `.venv`, every git command would have been blocked, not only commits |
| Commit gate | The baseline guard runs for commits without code; deleting the baseline does not switch the gate off; `git add <paths>` counts only those paths | A lowered baseline passed unchecked; unrelated dirty files blocked document commits |
| Task order | 09A before 06 | The lint uses the lookup tool's readers |
| `Partial` status row | Its tasks are *unknown* and the plan is *in progress* | A finished task must not be planned again |
| Lint L3 | M2 plans need Traces, Objective, Files, Commit; newer and inserted plans need all seven fields | Existing M2 tasks often use Steps or Behaviour in place of Changes |
| Plan drift | Shortened paths are matched by their ending; files a plan creates are not "missing" | The M2 plans shorten paths |
| `.claude/` | `settings.json` is kept LF, in the key order `claude plugin install` writes | Installing otherwise left a modified file |

**Still to do**

| Task | Open check |
|---|---|
| 09B, 10, 13 | One trial run each that you judge |
| 12 | One small real task delivered, and a forced conflict |
| 14 | A teammate installs from GitLab, after `main` there has the plugin. Tried here only from a local clone |

**Found while testing:** three links in the M1 Phase 6 plan (lines 62, 125, 130) are one `../` short. The M2 plans name files that do not exist, such as `backend/tests/test_ai_proxy_ask.py` (the file is `test_routes_ask.py`), `AI/README.md` and `backend/.env.example`.

