# CLAUDE.md — Project Guidelines

## Project Overview

Wiki AI Powered Server: a local AI harness that answers questions from uploaded documents and a curated knowledge base, with hallucination prevention and multi-user support.

## Commit Rules

Every commit **must** follow these rules:

1. **Atomic**: one commit = one objective. No overlapping concerns.
2. **Task-mapped**: the commit message subject must reference its task ID using the format `[TASK-<id>]`.
3. **Format**:
   ```
   <type>(<scope>): <short description> [TASK-<id>]

   <optional body — why, not what>

   Co-Authored-By: <the model that did the work> <noreply@anthropic.com>
   ```
4. **Types**: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `perf`.
5. **Scope**: the module or area affected (e.g. `ingestion`, `query`, `auth`, `frontend`).
6. **Subject line**: ≤ 72 characters, imperative mood, no trailing period.
7. **Never** bundle unrelated file changes in a single commit.

## Branch and Test Rules

- Code is changed on a branch per implementation (`feat/m<milestone>-p<phase>-<slug>`), never directly on `main`. Documents may be committed on `main`.
- All tests must pass before a code commit, and no suite may pass fewer tests than `.claude/test-baseline.json` says. Lower a number only when tests are removed on purpose.
- Tests live alongside source (`*.test.ts` / `test_*.py`).

## Team Commands

The `wiki-harness` plugin in `plugins/wiki-harness/` provides the commands, the agents and the commit checks. Install: [plugin README](plugins/wiki-harness/README.md).

| Command | Does |
|---|---|
| `/requirement [new PDF]` | Analyses a source against `Project topics.pdf`; drafts requirement and plan changes |
| `/make-plan [goal, phase or requirement file]` | Plans approved requirements |
| `/implement <phase or task range>` | Branches, checks the plan and runs dev-agents |
| `/report <overall, phase or subphase>` | Writes reports checked against code and a test run |

## Agent Architecture

This project uses a two-tier agent workflow:

- **architecture-agent** — plans work, checks plans against the code and delegates to dev-agents.
- **dev-agent** — implements a single task, writes the tests first, and verifies all pass.

See `plugins/wiki-harness/agents/` for the full agent definitions.

## Code Style

- TypeScript/Python: follow existing conventions in each sub-project.
- No unnecessary comments — only when the *why* is non-obvious.

Rules for planning documents, reports and the Python services are in `.claude/rules/` and load when matching files are read.
