# wiki-harness

Team plugin for the Wiki AI Server repository: four commands, two agents and test gates.

## Requirements

- Claude Code 2.1.295 or later (`claude --version`)
- Git for Windows on Windows: the hooks and scripts run in Git Bash
- The project's virtual environment, `AI-Harness/.venv` (see [AI-Harness/README.md](../../AI-Harness/README.md))

## Install

From a clone of the project. Git must already have saved your GitLab login.

```bash
claude plugin marketplace add https://git.fsoft-academy.edu.vn/ai-program/ai-application-engineer/workshop-hackathon-2.0/e3l2_kis_aiwikipage.git --sparse .claude-plugin plugins
claude plugin install wiki-harness@wiki-ai-team --scope project
```

The GitLab address works once this plugin is on GitLab's `main`. Before that, try it from your clone:

```bash
claude --plugin-dir plugins/wiki-harness
```

Update later with `claude plugin marketplace update wiki-ai-team` and then `claude plugin update wiki-harness@wiki-ai-team --scope project`.

## Commands

| Command | Does |
|---|---|
| `/requirement [new PDF]` | Analyses a course PDF against `Project topics.pdf`; drafts requirement and plan changes and waits for approval |
| `/make-plan [goal, phase or requirement file]` | Plans approved requirements |
| `/implement <phase or task range>` | Branches from the newest `main`, checks the plan and runs dev-agents |
| `/report <overall, phase or subphase>` | Writes reports checked against code and a test run |

## Checks

| When | Check |
|---|---|
| `git commit` | Subject format; no code on `main`; all suites at or above `.claude/test-baseline.json`; frontend build; asks about a `feat` or `fix` without tests and about a lowered baseline |
| A `dev-agent` finishes | No uncommitted code |
| A plan, requirement or report is edited | Broken links, forbidden sources, missing task fields, unknown IDs |

The checks run only inside Claude Code. A commit from a normal terminal is not checked.

## Develop

```bash
AI-Harness/.venv/Scripts/python.exe -m pytest plugins/wiki-harness/tests -q
```

Design: [plan](../../AI-Harness/docs/planning/AI_lvl2/milestone_2/plan_wiki_harness_plugin.md).
