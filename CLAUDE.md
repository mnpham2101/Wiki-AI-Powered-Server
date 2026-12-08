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

   Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
   ```
4. **Types**: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `perf`.
5. **Scope**: the module or area affected (e.g. `ingestion`, `query`, `auth`, `frontend`).
6. **Subject line**: ≤ 72 characters, imperative mood, no trailing period.
7. **Never** bundle unrelated file changes in a single commit.

## Agent Architecture

This project uses a two-tier agent workflow:

- **architecture-agent** — plans work: researches the request, designs an implementation plan with atomic tasks, and delegates to dev-agents.
- **dev-agent** — implements a single task given by architecture-agent, runs tests, and verifies all pass.

See `.claude/agents/architecture-agent.md` and `.claude/agents/dev-agent.md` for full agent definitions.

## Code Style

- TypeScript/Python: follow existing conventions in each sub-project.
- No unnecessary comments — only when the *why* is non-obvious.
- Tests live alongside source (`*.test.ts` / `test_*.py`).
- All tests must pass before a commit is made.
