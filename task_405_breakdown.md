# TASK-405 Breakdown — Agent Evaluation System

**Task list entries:** `TASK-405` Integration Testing & RAG accuracy (Giang
Luong Van, 24/09–26/09/2026, deliverable: *RAG Evaluation Report*) and
`TASK-503` AI answer quality — Relevance & Faithfulness (Giang Luong Van,
30/09–02/10/2026, deliverable: *AI Quality Assessment*). Both deliverables
come from the same underlying tool built here, so it is documented as one
task rather than duplicated across two breakdowns.

# Introduction

## What this is

An **agent-based evaluation system**: instead of hand-checking RAG answers
one by one, a *Test Agent* runs a question through the real pipeline and a
*Reviewer Agent* (an LLM acting as a Business Analyst) judges the answer's
faithfulness and relevance. Every verdict is persisted and stays
`pending_review` until a human approves or rejects it — the LLM judge is
advisory, the human decision is what actually counts as ground truth for the
two reports above.

```
question -> [ Test Agent: retrieve -> render -> complete ] -> answer + sources
         -> [ Reviewer Agent: LLM judge, BA persona ]        -> ReviewResult
         -> [ Agent Manager: assemble + persist ]            -> AgentRun (pending_review)
         -> [ Human: approve / reject via API ]              -> ground truth for TASK-405/503
```

## Why an agent system instead of a plain test script

A plain pytest script can call `/api/query` and assert on the answer, but it
cannot judge whether a *free-form* answer is faithful to context it has never
seen before — that needs an LLM. Two consequences follow directly:

- **The judge itself needs checking.** An LLM judge can be wrong in both
  directions (calling a correct paraphrase "unfaithful" because the wording
  differs, or calling a hallucination "faithful" because it echoes source
  vocabulary). Treating its verdict as final would silently corrupt the
  RAG Evaluation Report and the AI Quality Assessment. Hence *every* verdict
  is stored as `pending_review` and only becomes ground truth once a human
  approves it.
- **Faithfulness and relevance are judged from evidence the RAG pipeline
  actually retrieved, not from general knowledge.** So the Reviewer Agent is
  given the retrieved sources verbatim, and is told a claim not in those
  sources is a "fail" even if it happens to be true in general — this is
  what makes the check about *this pipeline's grounding*, not about whether
  the answer sounds plausible.

## What it delivers

- `AgentManager.run_case()` / `run_batch()` — the orchestration entry points.
- `TestAgent`, `ReviewerAgent` — the two agents, independently testable.
- Two persona files under `backend/app/agents/personas/*.md` (frontmatter +
  system prompt), the format the task was specifically asked for.
- JSON persistence per workspace (`AgentRun`, mutable in place for
  approve/reject), same convention as `app.api.storage`.
- An HTTP API: `POST /api/agent-runs`, `POST /api/agent-runs/batch`,
  `GET /api/agent-runs`, `GET /api/agent-runs/{id}`,
  `POST /api/agent-runs/{id}/approve`, `POST /api/agent-runs/{id}/reject`.
- 44 tests (34 unit, 10 over the real FastAPI app on fakes).

## What it does not do

- Does not add a new LLM port or a JSON-mode switch to `app.api.ports` —
  works within what TASK-303 already exposes (see *Known limitations*).
- Does not build the batch-runner CLI that reads a CSV/JSON question set and
  renders the final RAG Evaluation Report / AI Quality Assessment documents —
  `run_batch()` is the primitive that CLI will call; the CLI and the report
  templates are the next slice of TASK-405/503, not this one.
- Does not touch `app.api.deps` / `app.api.defaults` / any existing route —
  it reuses `deps.retriever` / `deps.renderer` / `deps.llm` exactly as
  `/api/query` wires them today.

# Concept

![Agent Evaluation Pipeline: a test question runs through the Test Agent (retrieve, render, complete), the Reviewer Agent judges faithfulness and relevance as an LLM, the Agent Manager persists the run, and a human approves or rejects the verdict before it counts toward the evaluation reports](assets/task-405-agent-eval-pipeline.svg)

## 1. Test Agent — get the real answer, not a fresh one

`TestAgent.run(workspace_id, question, ...)` calls the **exact same three
ports** `POST /api/query` calls — `Retriever.retrieve()`, then
`PromptRenderer.render()`, then `LLMClient.complete()` — so a test run always
reflects what a real user would actually see, never a second, drifting
implementation of "ask a question." If retrieval finds nothing, it returns
the same canned "no relevant information" answer `/api/query` uses, and
skips the LLM call entirely (nothing to answer from). It makes no LLM call of
its own; `personas/test_agent.md` documents its "run faithfully, don't answer
yourself" contract for humans and becomes a real system prompt only once
this agent needs one (e.g. generating question variants).

## 2. Reviewer Agent — an LLM judge, kept honest by strict parsing

`ReviewerAgent.review(question, sources, answer, expected_answer)` sends two
messages: the **persona** (`personas/reviewer_agent.md`, a Business Analyst
role) as the system message, and the question + retrieved sources + AI
answer (+ an optional reference answer, explicitly marked "guidance only,
not the sole standard of truth") as the user message. The persona asks for
exactly one JSON object:

```
{"faithfulness": "pass|fail|uncertain", "relevance": "pass|fail|uncertain",
 "confidence": 0.0-1.0, "reasoning": "..."}
```

`app.api.ports.LLMClient` has no JSON-mode/response-format switch, so the
model is not forced into valid JSON at the API level — parsing is therefore
defensive, in order: unwrap a ` ```json ` fence if present, `json.loads`,
check all four fields are present, check `faithfulness`/`relevance` are one
of the three allowed verdicts, check `confidence` is numeric and clamp it to
`[0, 1]`. **Any failure raises `AgentError` naming the raw model output**,
never falls back to a guessed verdict — a parse failure must look like a
failure in the report, not like a silent "uncertain."

`uncertain` is a real, intended outcome, not an error state: the persona is
explicitly told to prefer it over guessing when the sources are too thin.

## 3. Agent Manager — orchestrate once, persist once

`run_case()` calls the Test Agent then the Reviewer Agent, wraps the result
into an `AgentRun` (`status="pending_review"`), and persists it. `run_batch()`
runs a list of `BatchCase`s and returns a `BatchResult(runs, errors)` —
**one bad case (a flaky LLM call, a malformed judge response) is recorded in
`errors` and does not lose the runs already completed for the rest of the
set**, which matters once TASK-405 is running dozens of questions at once.

## 4. Persist — the same convention as the rest of the API

`storage.py` writes one JSON file per workspace under
`<data_dir>/agent_runs/<workspace_id>.json`, atomic write (`tmp` file +
`os.replace`) under an in-process lock — copied directly from
`app.api.storage`'s pattern for uploaded-file metadata, so there is one way
this codebase persists small per-workspace JSON state, not two.

## 5. Human review — the actual ground truth

`GET /api/agent-runs?workspace_id=&status=pending_review` lists what needs a
decision; `POST /api/agent-runs/{id}/approve` or `/reject` (body:
`{workspace_id, reviewer, note}`) records who decided, when, and why. Only
**approved** runs should be counted when TASK-405/503 aggregate pass rates —
a rejected or still-pending run is not evidence of anything yet.

## Key concepts

| Term | Meaning here |
| --- | --- |
| Test Agent | Thin adapter over the real retrieve/render/complete path; produces the answer under test, never judges it. |
| Reviewer Agent | An LLM judge, persona-driven, scored on two independent axes (faithfulness, relevance), never both collapsed into one verdict. |
| Faithfulness | Every claim in the answer is grounded in the retrieved sources; a true-in-general but ungrounded claim still fails. |
| Relevance | The answer actually addresses the question asked; a correct but off-topic answer still fails. |
| `uncertain` | An intentional third verdict for thin/ambiguous evidence — preferred over the judge guessing. |
| `AgentRun` | One question's full record: question, answer, sources, verdict, and (once decided) who approved/rejected it and why. |
| Human-in-the-loop | The Reviewer Agent's verdict is advisory; only a human `approve` makes a run count as ground truth. |

# Design decisions

- **Backend calls the LLM directly; no Claude Code / agent-SDK runtime.**
  Confirmed with the task owner: these "agents" are plain Python classes
  each holding one system prompt and calling `LLMClient.complete()` — they
  must run unattended as part of the product (an API endpoint, later a cron
  batch job), not only when a developer is driving Claude Code.
- **Personas are `.md` files, not `PromptRegistry` constants.** TASK-304's
  `PromptRegistry` versions and validates *RAG-answer* templates with
  `$variable` substitution; a persona here is one free-form role instruction
  with no templating to validate, so that machinery would not earn its keep.
  A BA can open and edit a persona file directly. This was also the literal
  ask in the task note (`.claude`-style agent `.md` files).
- **Reviewer Agent scores the RAG *answer*, not code.** The original task
  note bundled "code reviewer" and "BA" into one sentence; confirmed with the
  task owner that TASK-405/503 need the BA-facing check (does the answer
  hold up against its evidence), not a code-review agent. A code-reviewing
  agent, if still wanted, is a separate, unrelated tool.
- **Zero changes to `app.api.deps` / `app.api.defaults` / any existing
  route.** The feature reuses `deps.retriever`, `deps.renderer`, `deps.llm`
  exactly as they are already wired for `/api/query`, built lazily and
  cached on `request.app.state.agent_manager`. The only touch to
  `app.api.app` is two lines (import + `include_router`) — the smallest
  possible surface to reconcile against Minh's still-moving TASK-303 branch.
- **`run_batch` isolates failures per case.** A naive list comprehension
  would abort the whole batch on the first bad question; `BatchResult`
  keeps completed runs and failed cases apart instead.
- **Fail loudly, never fabricate a verdict.** Both a Test Agent pipeline
  failure and a Reviewer Agent parse/LLM failure raise `AgentError` with the
  raw output attached (truncated to 200 characters), rather than defaulting
  to a plausible-looking but invented result.
- **The workspace-must-have-documents check matches `/api/query`'s order:**
  configuration errors (503 agents not wired) are checked before the
  workspace-existence check (404), mirroring `routes_query.py` exactly, so
  the two endpoints fail the same way for the same class of misconfiguration.

# Subtasks

Each subtask = one objective = one commit-sized unit, tests alongside.

## ✅ [x] Subtask 1 — Persona loader and shipped personas

**Objective:** a human-editable `.md` format for an agent's role, and the two
personas this task needs.

- `Persona` (`persona_loader.py`): `name`, `model`, `system_prompt`.
- `load_persona(path) -> Persona`: `---` frontmatter (`name`, optional
  `model`, default `GPT-4o-mini`) + body as the system prompt. Every failure
  mode names the file: not found, missing frontmatter, unterminated
  frontmatter, malformed `key: value` line, missing `name`, empty body.
- `load_personas_dir(directory) -> dict[str, Persona]`: every `*.md`,
  duplicate `name` raises.
- `personas/test_agent.md`, `personas/reviewer_agent.md`.

## ✅ [x] Subtask 2 — Types

**Objective:** the value types every other piece shares.

- `models.py`: `SourceRef` (a trimmed, storage-independent copy of a
  retrieved chunk), `ReviewResult` (`faithfulness`, `relevance`, `confidence`,
  `reasoning` — both frozen), `AgentRun` (mutable — approve/reject updates it
  in place before re-persisting), `AgentError`.

## ✅ [x] Subtask 3 — Test Agent

**Objective:** produce the answer under test from the real pipeline.

- `TestAgent.run(workspace_id, question, *, process_id, mode, k)` ->
  `(answer, list[SourceRef])` (`test_agent.py`).
- Calls `Retriever.retrieve()` -> `PromptRenderer.render()` ->
  `LLMClient.complete()`, the same sequence `routes_query.py` uses; empty
  retrieval short-circuits to the canned no-evidence answer without an LLM
  call. `LLMError` from the pipeline's own LLM call becomes `AgentError`.
- `__test__ = False` on the class: pytest's collector otherwise tries to
  treat a class literally named `TestAgent` as a test case.

## ✅ [x] Subtask 4 — Reviewer Agent

**Objective:** an LLM judge for faithfulness and relevance, resilient to a
model that does not perfectly follow the "JSON only" instruction.

- `ReviewerAgent.review(question, sources, answer, expected_answer="")` ->
  `ReviewResult` (`reviewer_agent.py`).
- `_user_message`: question, formatted sources (or an explicit "no sources
  were retrieved" line), the answer, and the reference answer only if given.
- `_unwrap_code_fence` -> `json.loads` -> required-field check -> verdict
  enum check -> numeric confidence check -> clamp to `[0, 1]`. Every step
  raises `AgentError` with up to 200 characters of the raw output on failure.

## ✅ [x] Subtask 5 — Agent Manager and storage

**Objective:** orchestrate the two agents and persist every run.

- `AgentManager.run_case()` / `run_batch()`, `BatchCase`, `BatchError`,
  `BatchResult` (`manager.py`).
- `storage.py`: `save_run`, `list_runs`, `get_run`, `update_run` — one JSON
  file per workspace, atomic write under a lock, mirroring `app.api.storage`.

## ✅ [x] Subtask 6 — API and human review

**Objective:** expose the pipeline over HTTP, including approve/reject.

- `routes.py` + `schemas.py`: `POST /api/agent-runs`,
  `POST /api/agent-runs/batch`, `GET /api/agent-runs`,
  `GET /api/agent-runs/{run_id}`, `POST /api/agent-runs/{run_id}/approve`,
  `POST /api/agent-runs/{run_id}/reject`.
- `_manager(request)` builds `TestAgent`/`ReviewerAgent`/`AgentManager` from
  `request.app.state.deps` once and caches on `request.app.state` — no
  process-wide singleton, so each `TestClient` in tests gets its own,
  unshared manager.
- `_require_workspace` mirrors `routes_query.py`'s 404 check, run *after*
  the 503 config check to match its ordering.
- `app.api.app`: two lines added (import + `include_router`).

## ✅ [x] Subtask 7 — Tests

**Objective:** verify behaviour without network access, using the existing
fakes where the HTTP layer is under test.

- `backend/tests/agents/`: 34 unit tests (persona loader edge cases;
  Reviewer Agent JSON parsing — clean JSON, fenced JSON, out-of-range
  confidence, non-JSON output, missing field, unknown verdict, non-numeric
  confidence, LLM failure; Test Agent — answer/sources shape, no-evidence
  short-circuit, parameter pass-through, LLM failure; Agent Manager —
  orchestration order, persistence, per-case batch isolation; storage —
  round-trip, per-workspace isolation, update semantics).
- `backend/tests/api/test_agent_runs.py`: 10 tests over the real
  `create_app()` with `FakeRetriever`/`FakeRenderer` (reused from
  `tests/api/fakes.py`) and a local `_SequenceLLM` (the RAG-answer call and
  the judge call need *different* canned text, unlike the shared `FakeLLM`,
  which always returns one fixed string) — create/list/fetch, status
  filtering, approve/reject, unknown-run 404, batch with one failing case,
  no-evidence question, missing-workspace 404, unconfigured-ports 503.
- 363 passed, 1 pre-existing skip (needs a real `OPENAI_API_KEY`),
  unaffected by this change.

# Known limitations

- **A cached LLM gateway endpoint silently breaks the Reviewer Agent.**
  Verified against a real course-provided gateway key: its `/v2` path is
  documented to cache responses by prompt similarity, to serve repeated or
  similar prompts in milliseconds. Three test cases sharing the same
  question/sources but a different final answer (correct / hallucinated /
  off-topic) came back with the **identical verdict and reasoning text**,
  because the cache matched them as "similar enough." Switching to the
  gateway's non-cached path produced correct, distinct verdicts for all three
  (pass/pass, fail/pass, fail/fail). **Any LLM used as a judge must go
  through a non-cached endpoint**, or every evaluation number this system
  produces is meaningless. `OpenAILLM` (`app.api.defaults`) has no explicit
  `base_url` field — it only picks one up via the `OPENAI_BASE_URL`
  environment variable the `openai` SDK reads implicitly. Needs a decision
  (with the TASK-303 owner) on whether the Reviewer Agent should require its
  own explicit, non-cached LLM client instead of sharing `deps.llm`, and on
  whichever provider/gateway the team's real deployment key ends up using.
- **No batch-runner CLI or report renderer yet.** `run_batch()` is the
  primitive; turning a CSV/JSON question set plus the resulting approved
  runs into the actual "RAG Evaluation Report" / "AI Quality Assessment"
  documents is the next slice of work.
- **`LLMClient` has no JSON-mode switch.** The Reviewer Agent's parsing is
  defensive instead of relying on the provider enforcing valid JSON; adding
  a `response_format` option to the shared port (TASK-303) would remove a
  class of parse failures, but that is a shared-port change outside this
  task's footprint.

# Suggested order and commits

1 → 2 → 3 → 4 (Test Agent and Reviewer Agent are independent of each other) →
5 → 6 → 7, with each subtask's tests in its own commit or the same commit,
all tagged `Task-ID: TASK-405`.
