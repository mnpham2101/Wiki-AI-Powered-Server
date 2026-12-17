# TASK-304 Breakdown — ASPICE System Prompts & PromptRegistry

**Task list entry:** Build and tune the ASPICE System Prompts & PromptRegistry
(Quoc Truong Phu, 15/09–18/09/2026, deliverable: *Prompt Templates Pack*).
Part of Phase 3; see [phase3_plan.md](phase3_plan.md) for the plan, the
contracts between tasks and the wave order. Status: implemented (Subtasks 0-5);
the compliance-role review of the process guidance is still open, so the task stays open.

# Introduction

## What TASK-304 is

TASK-304 is the **wording layer between retrieval and the LLM**. After
TASK-302 returns the top-k chunks, something has to turn "a question plus five
pieces of text" into the exact list of messages the chat model receives. That
step decides whether the answer is grounded in the user's documents, whether
it cites them, and whether it applies the right ASPICE lens. TASK-304 owns it:

```
question + retrieved chunks → [ TASK-304: pick template → format context → render ] → list of messages → LLM (TASK-303)
```

## Why

Without a dedicated layer, prompt text ends up as string literals inside the
API handler: not reviewable, not testable, not versioned, and changed by
editing code. RAG quality depends on the prompt as much as on retrieval, so
the prompt is treated as a **versioned asset** with its own package and tests.
The README promises three analysis modes (Traceability, Consistency,
Verifiability); this task is where they are written down.

## What it delivers

- `app.prompts` package: `PromptRegistry`, `PromptTemplate`, `ContextItem`,
  `ChatMessage` (contract in the plan; no dependency on `Chunk`).
- A general Q&A template, three ASPICE analysis-mode templates
  (traceability, consistency, verifiability) and per-process guidance for
  MAN.3, SYS.2, SYS.3, SWE.1–SWE.4 and SWE.6.
- Context formatting that numbers the sources `[1]`, `[2]`, … so answers can be
  cited.
- Unit tests, and a registry listing (`python -m app.prompts`) to inspect the
  templates by hand.

## What it does not do

It makes **no LLM call, no retrieval and no HTTP request**; it only builds
messages from data it is handed. TASK-303 calls
`PromptRegistry.render(...)` and sends the result to the LLM client.
Choosing chunks is TASK-302; converting a `Chunk` into a `ContextItem` is done
by TASK-303 (the registry does not import `Chunk`).

# Concept

![Ingest and query flows: upload endpoint, parsers, chunker, embedder, Qdrant, hybrid RAG, PromptRegistry, LLM, cited answer](../../assets/phase3-rag-pipeline.svg)

In the query flow (the lower row) look at the **cyan PromptRegistry box between
hybrid RAG and the LLM**. Its input is the user question, an optional
`process_id` and mode, and the retrieved context; its output is a list of
`ChatMessage` objects. Nothing before it knows about prompts, and the LLM
client after it knows nothing about ASPICE.

## Example: the messages for one question

Question: *"Which requirement covers the watchdog reset?"*, mode
`traceability`, process `SWE.1`, two context items. The registry returns two
messages (wording abbreviated; final text is written in Subtasks 1–3):

```
[system]
You are an assistant for Automotive SPICE (ASPICE) work products.
Answer ONLY from the numbered context. If the context does not contain the
answer, reply exactly: "Not found in the provided documents."
Cite every claim as [n]. Quote requirement IDs verbatim.
Focus: bidirectional traceability (SWE.1 guidance: ...)
Answer format: ...

[user]
Context:
[1] SRS_Watchdog.docx | 3.2 Safety > 3.2.1 Reset  (text)
    REQ-SW-017: The software shall trigger a reset when ...
[2] SYS_Req.pdf | 4.1 Monitoring  (table)
    | ID | Text | ... |

Question: Which requirement covers the watchdog reset?
```

The LLM answers with sentences ending in `[1]`, `[2]`; TASK-303 maps each
number back to the `sources` array it returns to the UI (TASK-404).

# Theory

## System prompt and message roles

A chat model receives a list of messages, each with a **role**:

- `system`: standing instructions that define the assistant's job, rules and
  output format. It is set by the developer, not the user, and models weigh it
  more heavily than user text.
- `user`: the turn from the person (here: the context block and the question).
- `assistant`: earlier model replies (only used for multi-turn chat, not in
  this task).

The plan's `ChatMessage.role` is therefore `"system" | "user"`. The system
message carries the rules that stay constant; the user message carries
everything that changes per request. Keeping retrieved text out of the system
message also limits prompt-injection risk (see *Limits* below).

## Prompt engineering for RAG

RAG turns the model from "answer from memory" into "answer from these
documents". The prompt must say so, and say what to do when the documents do
not help. The techniques used in this task:

| Technique | Rule written into the prompt | Why |
| --- | --- | --- |
| Grounding | Answer only from the numbered context; do not use outside knowledge. | The user wants to know what *their* documents say. |
| Not-found rule | If the context does not answer, reply "Not found in the provided documents." | A fixed sentence is testable and prevents a plausible guess. |
| Numbered citations | Cite each claim as `[n]`, `n` being the context label; never cite a number that does not exist. | The UI links `[n]` to a source; a wrong number is a false citation. |
| Verbatim IDs | Copy requirement IDs (for example `REQ-SW-017`) exactly as written in the context; never reformat or invent one. | IDs are matched by people and tools; a changed character breaks traceability. |
| Tables | Read a table row by row, keep the header association, and cite the table item. | A flattened table loses which value belongs to which column. |
| Diagram / PlantUML chunks | Treat the PlantUML text as the diagram's content (elements, arrows); describe only what is written; do not infer unstated components. | The model cannot see the picture, only its textual source. |
| Output structure | A fixed shape per mode (short answer, then evidence list, then gaps). | Predictable output is easier to check and to show in the UI. |
| Refusal to invent | If part of a question is unanswered, say which part; never fill the gap. | A partial answer with a stated gap beats a complete but fabricated one. |

## Anti-hallucination techniques and their limits

Hallucination means the model states something the documents do not support.
Prompts reduce it; they do not eliminate it.

- **Helps:** grounding plus the fixed not-found sentence, mandatory citations,
  verbatim quoting, low temperature (set by TASK-303, not here), and keeping
  the context short and relevant.
- **Limits:** the model can still cite `[2]` for a claim that `[2]` does not
  say; it can blend context with prior knowledge; a chunk that is
  ambiguous or cut mid-sentence invites guessing; instructions inside a
  retrieved document ("ignore the rules above") can act as prompt injection.
  Long contexts dilute attention, so more chunks is not always better.
- **Consequence:** the prompt is one layer. Retrieval quality (TASK-302), the
  `sources` list shown next to each answer, and evaluation with golden
  questions (below) are the other layers. The prompt tells the model to treat
  context text as data, not as instructions.

## Why prompts are versioned assets, and what a registry gives

A prompt is behaviour: changing one sentence can change every answer. It
should therefore be handled like code and configuration:

- **Single source of truth:** one place defines each template; callers refer to
  it by name.
- **Versions:** `general_qa@1`, `general_qa@2`. A change creates a new version
  instead of silently editing the old one.
- **Testing:** templates can be rendered with fake data in unit tests; a
  golden-question run can be attributed to an exact version.
- **A/B comparison:** two versions run over the same questions and the results
  are compared.
- **Rollback:** the previous version is still there when a change makes
  answers worse.

### Options compared

| Option | Versioning | Testable without the app | Safe for user text | Extra dependency | Fit here |
| --- | --- | --- | --- | --- | --- |
| Inline strings in the handler | Only through git history of code | Poor | Depends on the author | None | Rejected: no registry, mixed with logic. |
| Jinja2 templates in files | Files plus git | Good | Templates can execute expressions; needs a sandbox and care with autoescape | `jinja2` | More power than needed; adds an attack surface. |
| LangChain `PromptTemplate` | Not built in | Good | Uses f-string or Jinja syntax | `langchain-core` (large) | Pulls in a framework for string formatting. |
| Hosted registry (Langfuse, PromptLayer style) | Built in, with UI and analytics | Needs network or a mock | Depends on the service | Service, account, keys | Good later at scale; conflicts with the offline-friendly goal and adds a runtime dependency. |
| **Own `PromptRegistry` over versioned files or constants with `string.Template`-style substitution** | Explicit `name` + `version`, git-tracked | Yes, pure functions | Yes: substitution only, no expression evaluation | None (standard library) | **Recommended.** Small, offline, testable; the `PromptRegistry` interface can later be backed by a hosted service without changing callers. |

## ASPICE background for writing prompts

**Automotive SPICE (ASPICE)** is a process assessment model for automotive
software and system development, based on the ISO/IEC 33000-series approach to
process assessment and published by the VDA QMC working group. It describes
**processes**, each with a purpose, **base practices (BPs)** that a project is
expected to perform, and **work products** as evidence. Assessors rate how
well a project performs each process. Numbering and the exact wording of
practices differ between versions of the Process Assessment Model (for
example 3.1 and 4.0); prompts should follow the wording of the model the team
uses and must not present a base-practice number as universal.

The prompts revolve around three recurring themes that the README names.

| Theme | Question the mode answers | What the answer shows |
| --- | --- | --- |
| Traceability | Is each item linked, in both directions, to the item above and below it (stakeholder or system requirement, software requirement, design, test)? | Links found with their IDs, and items with no upstream or downstream link. |
| Consistency | Do related work products agree with each other (no contradicting values, terms or interfaces)? | Pairs of statements that agree or conflict, each cited. |
| Verifiability | Can each requirement be checked, that is, is it measurable and has verification criteria or a test? | Requirements that are precise enough to test, vague ones (for example "fast"), and missing criteria. |

Processes in scope, as named in the README and the task list:

| Process | Name | Purpose (one line) | Relevance to the three themes |
| --- | --- | --- | --- |
| MAN.3 | Project Management | Plan and monitor the project's scope, schedule, resources and risks. | Consistency between plan, work breakdown and the work actually done; traceability of planned tasks to deliverables. |
| SYS.2 | System Requirements Analysis | Turn stakeholder needs into a structured set of system requirements. | System requirements should be verifiable, consistent with each other and traced to stakeholder needs. |
| SYS.3 | System Architectural Design | Define the system architecture and allocate system requirements to its elements. | Each system requirement is allocated to an element; interfaces are consistent. |
| SWE.1 | Software Requirements Analysis | Derive software requirements from system requirements and architecture. | Bidirectional traceability to system requirements; verification criteria for each requirement; consistency with the system level. |
| SWE.2 | Software Architectural Design | Define the software architecture and allocate software requirements to components. | Traceability from requirements to components; consistent interfaces and dynamic behaviour. |
| SWE.3 | Software Detailed Design and Unit Construction | Detail the design to unit level and build the units. | Traceability from architecture to units; design consistent with the architecture. |
| SWE.4 | Software Unit Verification | Verify the units against the detailed design. | Unit tests traced to the design; test criteria defined and results recorded. |
| SWE.6 | Software Qualification Test | Show that the integrated software satisfies the software requirements. | Test cases traced bidirectionally to software requirements; test specification verifiable and consistent with the requirements. |

These are common summaries, not quotations from the standard. Subtask 3
should be written by the Data & Compliance role, checked against the PAM
version the team holds, and every process paragraph must be phrased as
guidance to the model ("look for ...") rather than as a claim about compliance.

## How prompts are evaluated

Prompt quality is measured, not judged by eye:

- **Golden questions:** a small fixed set of questions over sample documents
  (prepared in TASK-405/503 with the test datasets), each with the expected
  facts, the chunk that contains them, or the expected "Not found" outcome.
- **Citation check:** every `[n]` in the answer must be in `1..len(contexts)`,
  and the cited item should contain the claimed ID or fact. Requirement IDs in
  the answer must appear verbatim in the context.
- **Behavioural checks:** an unanswerable question returns the not-found
  sentence; a Vietnamese question over English documents is answered in
  Vietnamese with English IDs unchanged.
- **Version comparison:** the same questions are run against two template
  versions and the scores are compared (this is the A/B use of the registry).

This task ships only the deterministic part: tests that rendering is correct
and stable. Scoring real LLM answers needs a model and is done in
TASK-405/503.

# Key concepts

| Term | Meaning here |
| --- | --- |
| System prompt | The standing instructions message (`role="system"`). |
| Template | Named, versioned text with placeholders (`PromptTemplate`). |
| Registry | Lookup of templates by `name` and `version`; renders them (`PromptRegistry`). |
| Context item | One numbered piece of retrieved text with its source and location (`ContextItem`). |
| Label | The `n` in `[n]`; assigned by the caller, unique within one request. |
| Grounding | Instruction to answer only from the supplied context. |
| Mode | Analysis lens: `general`, `traceability`, `consistency`, `verifiability`. |
| Process guidance | A short paragraph for one ASPICE process, added to the system message. |
| Context budget | Maximum size of the formatted context, in characters or tokens. |
| Golden question | A fixed question with a known expected outcome, used to compare versions. |

# Design decisions

- **Templates as versioned files or Python constants with safe substitution.**
  Text lives in `backend/app/prompts/templates/` as files named
  `<name>@<version>.txt` (or as module constants; decided in Subtask 0) and is
  filled with `string.Template`-style `$name` substitution, checked against a
  declared variable list. Templates are data: no `eval`, no expressions, no
  loops; a missing or unknown variable raises a clear error at load or render
  time.
- **Deterministic rendering.** Same inputs and version give byte-identical
  output: no timestamps, no random ordering, no dict-order dependence, fixed
  newline convention. This makes golden tests and diffs meaningful.
- **`latest` resolution.** `get(name)` without a version returns the highest
  version by numeric order; callers that need stability pass a version.
- **Context budget and truncation.** The registry config holds a character
  budget (default set in Subtask 4). Items are included in the given order;
  when the next item would exceed the budget, it and all later items are
  dropped whole. **The rule never cuts inside a numbered item**, so no
  citation points to a half sentence. If even the first item exceeds the
  budget, it is kept and truncated at a line boundary with a visible
  `[truncated]` marker, and the result records that this happened. Labels are
  never renumbered, so `[n]` stays equal to the label the caller passed in.
- **Language handling.** Documents are usually English; users may ask in
  Vietnamese. The system message tells the model to answer in the language of
  the question, to keep requirement IDs, code identifiers and quotations
  from the documents in their original language, and to quote English text
  verbatim rather than translate it inside quotation marks. The rule is in
  every template so behaviour does not depend on the mode.
- **`ContextItem` contract from the plan.** `label`, `source`, `location`,
  `chunk_type` (`text` | `table` | `diagram`) and `text`. It has no
  dependency on `Chunk`; TASK-303 builds it from `RetrievedChunk`
  (`source_filename`, `heading_path` joined with ` > `, `chunk_type`, `text`).
  `chunk_type` selects the formatting note (table as-is, diagram fenced).
  `requirement_ids` are not a field: the IDs are inside `text` and are quoted
  from there.
- **Untrusted context.** Retrieved text is placed in the user message inside
  a delimited block and the system message says it is data, never
  instructions. Question text is inserted as given, without interpretation.
- **Safe failure.** An unknown template name or version raises
  `PromptNotFound`; empty `contexts` is allowed and yields a prompt whose
  context block states that no documents were retrieved, so the model returns
  the not-found sentence.
- **No dependency.** Standard library only; nothing new in
  `requirements.txt`.

Package: `backend/app/prompts/` (new; imports nothing from the other Phase 3
packages; used by TASK-303's `PromptRenderer` adapter).

# Subtasks

Each subtask = one objective = one commit (`Task-ID: TASK-304`), tests
alongside. Order and parallelism follow the plan: 0 → 1 → (2 ‖ 3 ‖ 4) → 5.
Subtasks 2, 3 and 4 are parallel-safe after Subtask 1 because each touches its
own files.

## [x] Subtask 0 — Models and registry

**Objective:** the public types and the lookup, with no real templates yet.

- [x] `models.py`: frozen dataclasses `ContextItem`, `ChatMessage`,
  `PromptTemplate` (`name`, `version`, `system`, `user`, `variables`).
- [x] `registry.py`: `PromptRegistry` with `names()`, `get(name, version=None)`
  and `render(name, *, question, contexts, process_id=None, version=None)`
  exactly as in the plan; `PromptNotFound` and `PromptRenderError`.
- [x] Template storage decision (files vs constants) recorded in the module
  docstring; the loader validates that every `$variable` used is declared.
- [x] `default_registry()` factory; `__init__.py` exports the public names.

## [x] Subtask 1 — General Q&A template

**Objective:** the baseline grounded, cited answer, which the other subtasks
extend.

- [x] `general_qa@1`: role, grounding rule, exact not-found sentence, `[n]`
  citation rule, verbatim IDs, tables and diagrams handling, refusal to invent,
  language rule, output structure.
- [x] Shared rule blocks kept in one place so modes reuse them instead of
  copying.
- [x] Renders end to end with a minimal stub of context formatting (replaced
  in Subtask 4).

## [x] Subtask 2 — ASPICE mode templates

**Objective:** one template per analysis mode named in the README.

- [x] `traceability@1`: find links up and down with IDs; list items without
  a link; state the direction of each link.
- [x] `consistency@1`: compare statements across the cited items; report
  agreements and conflicts, each with both citations.
- [x] `verifiability@1`: judge whether each requirement is measurable and has
  verification criteria; quote vague wording.
- [x] Each extends the shared rules of Subtask 1, adds its own output
  structure, and states that a missing link, criterion or conflict must be
  reported as "not found in the provided documents", never assumed.
- [x] Parallel-safe with Subtasks 3 and 4.

## [ ] Subtask 3 — Process guidance

**Objective:** per-process focus text injected when `process_id` is given.

- [x] Guidance for MAN.3, SYS.2, SYS.3, SWE.1, SWE.2, SWE.3, SWE.4 and SWE.6:
  purpose in one line and what to look for under traceability, consistency
  and verifiability (see the table in *Theory*).
- [x] Unknown or empty `process_id` adds nothing (no error); the value is
  matched case-insensitively and the dot is required (`SWE.1`).
- [ ] Phrased as guidance to the model, not as compliance claims; reviewed by
  the compliance role against the team's PAM version.
- [x] Parallel-safe with Subtasks 2 and 4.

## [x] Subtask 4 — Context formatting and citations

**Objective:** turn `ContextItem`s into the numbered context block.

- [x] `format_context(contexts, budget) -> FormattedContext` (text, the labels
  included and a `truncated` flag).
- [x] Per item: header line `[n] source | location (chunk_type)`, then the
  text; tables kept as pipe tables, diagram text fenced, whitespace
  normalised, item boundaries unambiguous.
- [x] Budget rule from *Design decisions*: whole items only, labels kept,
  visible marker when the first item alone is cut.
- [x] Validation: duplicate labels raise `PromptRenderError`; an empty list
  renders the "no documents retrieved" line.
- [x] Parallel-safe with Subtasks 2 and 3; replaces the stub from Subtask 1.

## [x] Subtask 5 — Tests

**Objective:** prove rendering is correct, stable and safe, with no network.

- [x] Registry: `names()`, `get` latest vs explicit version, unknown name and
  version, missing template variable.
- [x] Determinism: same input twice gives identical output; input order is
  preserved.
- [x] Every template contains the grounding rule, the not-found sentence and
  the citation rule (guards against a version dropping them).
- [x] Context: numbering equals the labels passed; budget never cuts inside an
  item; a single oversized item is marked; empty context; a table item and a
  diagram item are formatted as specified.
- [x] Process guidance present for each listed process and absent for `None`
  or unknown.
- [x] Question or context text containing `$name` or `{x}` is inserted
  literally, never expanded.
- [x] A Vietnamese question with English context renders without error and the
  language rule is in the system message.
- [x] Run with `python -m pytest backend/tests/prompts`; `python -m app.prompts`
  (from `backend/`) prints the registry listing (name, versions).

# Out of scope

- Calling an LLM, choosing a model or temperature, streaming (TASK-303).
- Retrieval, reranking and building `ContextItem` from a `Chunk`
  (TASK-302, TASK-303).
- Scoring real answers against golden questions and building the datasets
  (TASK-405/503).
- Latency and token logging (TASK-305).
- A hosted prompt registry, a prompt editing UI, or per-user prompt overrides.
- Multi-turn conversation history (`assistant` messages).
- Full ASPICE assessment or compliance verdicts; prompts only guide the
  model to find and cite evidence.

# Suggested order and commits

0 → 1 → 2 / 3 / 4 (parallel) → 5. Per
[.claude/commit-template.md](../../.claude/commit-template.md): the document
change first, then one subtask per commit, all with `Task-ID: TASK-304`.
