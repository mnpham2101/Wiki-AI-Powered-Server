# Phase 6 — RAG pipeline & evaluation (Milestone 2)

> Gap-analysis sections: §1.11 Full RAG Pipeline (loaders excluded, see Phase 4), §1.12 RAG Evaluation, plus §2.1 recommendations #5, #7 and #10 and the §3 rows "Citation validation", "Feedback memory system" and "Persona-driven evaluation agents" · M1 source plans: [Phase 6](../milestone_1/phase-6-integration-use-cases.md) (RAG chain, `/ai/rag/query`, `/api/ask`, UC-1/UC-2 harness, core-KB embed on curator accept), [Phase 0](../milestone_1/phase-0-architecture-environment.md) §3.3/§3.4 (endpoints), §3.6 (logging), §3.9 (X1, X2, X8, X14) · Capstone reference: `backend-backup/app/api/{routes_query,routes_langchain,routes_stream,routes_chat_memory,schemas}.py`, `app/rag/langchain_chain.py`, `app/agents/{reviewer_agent,persona_loader,manager,test_agent,storage,routes,models}.py`, `app/agents/personas/*.md`, `backend-backup/tests/api/{test_query,test_feedback_memory,test_flow,test_streaming_and_mcp}.py`, `tests/agents/*`

## 1. Introduction

### What this phase changes and why

Phase 6 is where the other five M2 phases come together into one answer path and one evaluation path. It changes four areas.

**Grounded answers**

- M1's answer chain retrieves, formats `[D1]`/`[K1]` context, runs `prompt | llm | StrOutputParser()` and returns whatever the model wrote. Nothing checks that the cited labels exist, and an uncited or invented answer reaches the user unchanged.
- M2 adds the capstone's citation validation (`_validate_citations`) and makes the grounding decision explicit. When validation fails, the user gets a **grounded refusal** instead of the unchecked text.
  - The capstone only flagged such answers (`grounded=false`) and still returned them. Level-2 AI-08 names this as a defect.
- The `[Dn]`/`[Kn]` labels are kept from M1. The capstone used bare `[n]`, which cannot tell user documents from core knowledge (AI-08).

**Two engines, one contract**

- **Manual engine:** the capstone's `routes_query.query` shape, built from P1 ports (`Retriever` → `PromptRegistry.render` → `LLM.complete`).
- **LCEL engine:** the full course §1.5 chain `{"context": retriever | format_docs, "question": RunnablePassthrough()} | prompt | llm | StrOutputParser()`. It now runs on P5's LangChain `BaseRetriever` adapter and the gateway `ChatOpenAI` (gap §2.1 #5).
- Both engines feed the same post-processing step (validation, grounding policy, sources). They are selected with `engine` on one `/api/ask`.
  - The capstone's LCEL route returned no sources and skipped validation. It also hard-coded Gemini, and it imported `RunnablePassthrough` without using it (`langchain_chain.py` passes `lambda x: x["question"]`).

**Feedback memory and streaming**

- The capstone's JSON-file feedback memory moves into a SQLite table (D2), scoped per user.
- The similar-question check moves from a second frontend call into the backend's ask route, so the warning arrives in the same response.
- Grounding failures are auto-saved from both the JSON and the streamed route. The capstone saved them only from the JSON route.
- A streamed answer (`/api/ask/stream`) uses P2's SSE transport. Its `final` event carries the validated result, so the client can replace a streamed draft with the refusal.

**Evaluation**

- M1 has no evaluation apart from substring assertions in the UC tests.
- M2 ports the capstone's evaluation layer into the AI service (`AI/ai/eval/`):
  - `ReviewerAgent`: an LLM judge that scores faithfulness and relevance, with defensive JSON parsing.
  - Persona Markdown files loaded by `persona_loader`.
  - `AgentManager`: batch evaluation in which one failing case does not stop the others.
- Storage and human approval of verdicts move to the backend, in SQLite, with role checks.
- **Beyond the capstone**, M2 adds ragas metrics (faithfulness, answer_relevancy, context_precision, context_recall), as gap §2.1 #7 and AI-04 ask.
- The capstone's `TestAgent` copied the retrieve → render → complete steps and skipped validation. M2 evaluates the real pipeline function, so a verdict describes what users actually see.

**Personas.** The capstone's personas are ASPICE-specific. M2 handles them as follows:

| Persona | M2 treatment | Reason |
|---|---|---|
| `reviewer_general.md` | **Generalised**; it stays the required default (`DEFAULT_REVIEW_MODE`) | It already judges only faithfulness and relevance. Only the "Business Analyst" framing is removed. |
| `reviewer_verifiability.md` | **Split.** Its rule "a missing criterion must be reported as not found, never assumed" becomes a new generic `reviewer_grounding.md`. The requirement-measurability part goes to the domain pack. | The grounding rule applies to any document QA. It also checks that every `[Dn]`/`[Kn]` points at a passage that states the claim. |
| `reviewer_traceability.md`, `reviewer_consistency.md` | **Domain-only.** They move to an optional `personas/domain/aspice/` pack, which is off by default | They judge ASPICE work-product links and conflicts, which do not apply to general documents. |
| `test_agent.md` | **Dropped** | The capstone never loaded it: it was documentation for `TestAgent`, which M2 replaces with the real pipeline. |

### Inputs

| Input | From |
|---|---|
| `answer_question`, `RAG_PROMPT`, `format_context` (`[Dn]`/`[Kn]`), `NOT_FOUND`, `POST /ai/rag/query`, `AIClient.rag_query`, `POST /api/ask`, `integration_tests/` harness, UC-1/UC-2/isolation tests, core-KB embed on curator accept (P6-16/17), Falcon v1/v2 + glossary test data | M1 P6 |
| `AIDeps`, the ports `LLM` / `Retriever` / `Reranker`, `httpx` `AIClient` (sync + async; P1 names the ask method `AIClient.ask`), settings `from_env`, port fakes `FakeLLM` / `FakeRetriever`, `make_client(**ports)` | M2 P1 |
| `LLM.complete` / `LLM.stream` adapters (gateway default, Gemini optional), LangChain chat model for LCEL, prompt registry with modes and delimited context blocks, SSE transport (AI-side event stream + backend relay) | M2 P2 |
| Qdrant `harness_chunks` with payload `owner_type`, `owner_id`, `doc_id`, `version`, `chunk_id`, filter delete on replace | M2 P3 |
| Human chunk-review gate: the "approve" step in UC-1/UC-2 | M2 P4 |
| Hybrid `Retriever.retrieve` (dense + BM25 → RRF → rerank), scoped to user + core; LangChain `BaseRetriever` adapter | M2 P5 |
| Capstone patterns listed in the header | `backend-backup/` |

### Outputs

| Output | Used by |
|---|---|
| `AI/ai/rag/`: `RagPipeline` (manual engine), `build_lcel_chain` (LCEL engine), `finalize_answer` (shared citation validation + grounding policy), `stream_answer` | `/ai/rag/query`, `/ai/rag/stream`, eval, P1's MCP `query_workspace` |
| `POST /ai/rag/query` and `POST /ai/rag/stream` (`engine`, `mode`, `strategy`, `k`) | backend `AIClient` |
| `POST /api/ask` (extended, additive) and `POST /api/ask/stream` (SSE) | frontend, MCP |
| Backend `app/feedback/`: SQLite table `feedback_memory`, similar-question check, auto-save; `POST /api/feedback`, `GET /api/feedback` | ask routes, frontend thumbs |
| `AI/ai/eval/`: `ReviewerAgent`, `persona_loader`, `personas/`, `run_eval_case`, the `AnswerEvaluator` port with a ragas adapter and an optional cosine check; `POST /ai/eval/case` | backend eval routes |
| Backend `app/evaluation/`: SQLite tables `eval_runs`, `eval_reviews`, `eval_batch_errors`; batch loop; `POST /api/eval/runs`, `GET /api/eval/runs[/{run_id}]`, `POST /api/eval/runs/{run_id}/approve` and `/reject`, `GET /api/eval/summary`, `GET /api/eval/review-modes` | curators, admins, frontend |
| UC-1 / UC-2 / core + isolation tests re-run on the M2 stack, a streaming variant, an eval smoke run, and `@pytest.mark.live` variants | milestone acceptance |

### What stays unchanged from M1

- `POST /api/ask` stays the one public entry point. The backend still sends **the caller's** `user_id` from `X-User-Id` and never from the body. The AI side still retrieves only the user's own chunks plus core.
  - The capstone took `workspace_id` from the request body, with no caller identity.
- No evidence → no LLM call → the fixed `NOT_FOUND` sentence. Both M1 and the capstone do this.
- `[Dn]` / `[Kn]` labels and `sources[]` are built from the retrieved chunks, never parsed from the model's text. The `label` field stays.
- The approval gate (X8): a question asked after Replace but before Approve still answers from v1.
- Core-KB embedding on curator accept (X1, P6-16/17). It now writes `owner_type=core` payloads through P3.
- Logging rules: question and answer text are never logged, only lengths, ids and a capped preview. M1's events `ask.received`, `ask.answered`, `rag.query`, `rag.context` and `rag.answer` stay, and new events are added.
  - The capstone `print`ed chunk text to stdout.
- Plain `def` for routes that make nested service calls (A7). The streaming routes are the one exception and use P2's async transport.
- The use-case data (Falcon v1/v2, Brightwater glossary, `questions.json`). It is extended, not replaced.
- Tests are offline with fakes by default; real-provider tests use `@pytest.mark.live` (D7).

## 2. Migration table

| # | Item | M1 (from) | M2 (to) | Why it is better | Gap § / capstone source | L2 req |
|---|---|---|---|---|---|---|
| 1 | Answer pipeline (manual engine) | `answer_question(user_id, question, strategy, k, *, llm, client, embedding_function)`: calls P5 `retrieve` directly, then `format_context`, then `RAG_PROMPT \| llm \| StrOutputParser()` | `RagPipeline(retriever, renderer, llm, settings)` built from P1 `AIDeps`. `answer(user_id, question, *, mode, strategy, k)` → `Retriever.retrieve` (hybrid + rerank, P5) → `renderer.render("rag.answer", mode, question, contexts)` (P2) → `LLM.complete` → `finalize_answer` | Every collaborator is a port, so the gateway, Gemini, Qdrant and Chroma can be swapped without touching the pipeline. Tests use `FakeRetriever` and `FakeLLM` instead of monkeypatching `retrieve`. Kept from M1: user scope comes from the caller and question text is never logged. The capstone logged chunk text with `print`. | §1.11 "Manual RAG" (MATCH); `app/api/routes_query.py::query`, `build_contexts`, `build_sources` | CORE-02, AI-01 (prep) |
| 2 | LCEL engine | Only steps 2–4 of §1.5 (`prompt \| llm \| StrOutputParser()`). Retrieval runs outside the chain because a retriever inside the dict loses `sources`. | The full §1.5 chain `{"context": lc_retriever \| format_docs, "question": RunnablePassthrough()} \| prompt \| llm \| StrOutputParser()`. It uses P5's `BaseRetriever` adapter and P2's gateway `ChatOpenAI`. Sources are kept by wrapping it as `RunnableParallel({"docs": lc_retriever, "question": RunnablePassthrough()}).assign(answer=…)`. Output goes through the same `finalize_answer`. | The taught LCEL shape is now complete, including the retriever and `RunnablePassthrough` in the dict, and it still returns sources. The capstone's chain returned no sources and skipped validation. It also hard-coded `ChatGoogleGenerativeAI`, raised if `GEMINI_API_KEY` was missing, and imported `RunnablePassthrough` without using it. | §1.11 LCEL / `RunnablePassthrough` / `StrOutputParser` (MATCH, partly overstated); §2.1 #5; `app/rag/langchain_chain.py::create_langchain_rag_chain`, `format_docs`; `app/api/routes_langchain.py::query_via_langchain` | CORE-02, AI-06 (prep) |
| 3 | Engines side by side | One engine | `engine: "manual" \| "lcel"` (default `manual`) on `/api/ask`, `/api/ask/stream` and `/ai/rag/*`. Both engines return the same response model. A parity test feeds the same fakes to both and expects identical `sources` and validation flags. | The course API and the capstone API can be compared on one endpoint with one contract, as the gap analysis §2 advises. The capstone had two unrelated routes (`/api/query`, `/api/langchain/query`) with different request and response models. | `routes_query.py` vs `routes_langchain.py` (`LangChainQueryResponse` has no sources) | CORE-02 |
| 4 | Citation labels | `[D1]…` for user documents and `[K1]…` for core, with separate counters, in `sources[].label` | Kept. The validator accepts `[D3]`, `[K1]`, `[D1][K2]` and `[D1, K2]`. Unknown prefixes count as issues. `[W1]` is reserved for AI-18 web sources. | **Kept from M1.** The capstone's bare `[n]` (`_extract_citation_labels`, regex `\[(\d+)\]`) cannot tell a user's private document from core knowledge, which AI-08 requires. | `routes_query.py::_extract_citation_labels` | AI-08, FE-02.1 |
| 5 | Citation validation | None. An answer citing `[D9]` when only 4 chunks were retrieved, or citing nothing, passes. | `validate_citations(answer, sources) -> (valid, issues)` in `AI/ai/rag/citations.py`. It reports "missing citations" when evidence exists but no label is cited, and it reports every cited label that is not in the retrieved set. Event `rag.validated valid= issues=`. | A model that invents a source or answers from memory is detected on every answer. Sources come from the retrieved chunks, never from the model's text. The capstone tests already prove both checks (`test_citation_validation_flags_missing_or_invalid_labels`, `test_labels_in_prompt_equal_labels_in_sources`). | §3 "Citation validation"; `routes_query.py::_validate_citations` | AI-08 |
| 6 | Grounding decision | Implicit: the only "ungrounded" case is "no chunks" | `grounded = evidence_count > 0 and citation_valid and answer is not the NOT_FOUND sentinel`. The model is told to reply with the exact sentinel when the context lacks the answer, and the check compares against that exact string. | Deterministic. The capstone guessed from substrings (`"not found"`, `"insufficient"` anywhere in the answer). That marks a correct answer such as "error code 404 not found [1]" as ungrounded, and it misses refusals that use other words. | `routes_query.py::query` (`grounded = … "not found" not in normalized …`) | AI-08, AI-12 |
| 7 | Refusal / fallback | `NOT_FOUND` only when retrieval is empty; otherwise the raw LLM text is returned | Grounding policy `GROUNDING_POLICY=refuse` (default). An ungrounded answer is replaced by a fixed grounded refusal that names the sources consulted. The draft is kept only in `feedback_memory` (origin `auto`). `GROUNDING_POLICY=flag` keeps the capstone behaviour (answer returned with `grounded=false`). | The user never receives an unverified claim as an answer, which is the project's core promise (hallucination prevention). The capstone saved a feedback record but still showed the ungrounded text, which AI-08 lists as a defect. The `flag` switch keeps the capstone behaviour available for demos and evaluation. | `routes_query.py::NO_EVIDENCE_ANSWER`; `tests/api/test_query.py::test_no_evidence_skips_the_llm` | AI-08, AI-12 |
| 8 | Ask response contract | `{answer, sources[{label, doc_id, version, source, chunk_index}]}`; request `{question, strategy, k?}` | Additive. The request gains `engine`, `mode` (P2 registry modes), `session_id?` and `strategy` with `hybrid` as the new default (P5). The response gains `grounded`, `citation_valid`, `citation_issues[]`, `evidence_count`, `refused`, `warnings[]`. Each source also gains `chunk_id`, `heading_path`, `content_type` and `score`. | Old M1 clients keep working, since all additions are additive. The UI can show a grounding badge and warnings without guessing. P1's MCP `query_workspace` gets citation flags. The capstone's `QueryResponse` had the flags but no `refused` and no D/K labels. | `app/api/schemas.py::QueryRequest`, `QueryResponse`, `Source` | AI-06 (prep), AI-08, FE-02.1 |
| 9 | Feedback memory store | None | Backend `app/feedback/`. SQLite table `feedback_memory(id, user_id FK ON DELETE CASCADE, session_id, question, answer, verdict 'helpful'\|'not_helpful', comment, chunk_ids JSON, origin 'user'\|'auto', created_at)`, indexed on `(user_id, created_at)`. `POST /api/feedback` and `GET /api/feedback` read the user only from `X-User-Id`. | Transactions and indexed queries. The capstone's `feedback_memory.json` is one file for all workspaces, rewritten in full on each save with no lock, so concurrent saves lose records. It stored positional labels `[1, 2]` that mean nothing outside the original query. M2 stores stable `chunk_id`s. Deleting a user also deletes their records. | §3 "Feedback memory system"; `app/api/routes_chat_memory.py::save_feedback_memory_record`, `_read_json`, `_write_json`; `tests/api/test_feedback_memory.py` | BE-04 (SQLite, not PostgreSQL), AI-08 |
| 10 | Similar-question warning | None | Before calling the AI, `/api/ask` scores the question against the caller's own `not_helpful` records. It keeps the capstone formula (Jaccard of word sets × 0.7 + phrase containment × 0.3), applies a threshold `FEEDBACK_SIMILARITY_MIN` (default 0.5) and requires at least 3 tokens. It returns up to 3 hits as `warnings[{kind:"similar_feedback", question, comment, created_at, score}]`. | One round trip instead of a second frontend call. Every hit is relevant because of the threshold: the capstone returned any score > 0, so one shared word such as "the" triggered a banner. Users never see another user's questions. Kept from the capstone: the cheap, explainable formula. | `routes_chat_memory.py::_question_similarity`, `suggest_similar_feedback_memory`; capstone UI `AI-Harness/frontend/app.js::fetchSimilarMemories`, `addSimilarMemoryBanner` | CORE-02, AI-08 |
| 11 | Auto-save on grounding failure | None | The backend saves a `not_helpful`, `origin=auto` record whenever the AI returns `grounded=false`, from both `/api/ask` and the `final` event of `/api/ask/stream`. The comment holds the `citation_issues`. Event `feedback.auto_saved`. If the save fails, the error is logged and the answer is still returned. | Every weak answer is captured, whichever route produced it. The capstone saved only from `/api/query`, not from `/api/query/stream`. Its only test of this feature asserts a 500 caused by a missing LLM, so it does not test auto-save at all. | `routes_query.py` (two `save_feedback_memory_record` calls); `routes_stream.py::query_stream` (none); `test_feedback_memory.py::test_query_auto_saves_feedback_when_answer_is_not_grounded` | AI-08 |
| 12 | Streaming RAG answer | None (JSON only) | `POST /api/ask/stream` → P2 SSE relay → `POST /ai/rag/stream`. Events: `start {sources, warnings, engine}` → `delta {text}`… → `final {answer, grounded, citation_valid, citation_issues, refused}` → or `error {message}`. Validation runs on the buffered text before `final`; if the answer is refused, `final.answer` replaces the streamed draft. A client disconnect cancels the upstream LLM stream. | Users see tokens as they arrive (FE-02.4), and the stream ends with the same validated result as the JSON route. Sources arrive first, so badges can render early. The capstone sent sources only at the end, skipped auto-save, and had a single test asserting only that `"data:"` appears. | §1.2 `stream=True` (MATCH); §3 "streaming SSE endpoints"; `app/api/routes_stream.py::query_stream`; `tests/api/test_streaming_and_mcp.py::test_streaming_query_returns_sse_chunks` | FE-02.4, AI-22 |
| 13 | LLM-as-judge | None | `AI/ai/eval/reviewer.py::ReviewerAgent(llm, persona, timeout).review(question, sources, answer, expected_answer) -> ReviewResult(mode, faithfulness, relevance, confidence, reasoning)`. Verdicts are `pass` / `fail` / `uncertain`. Parsing is defensive: a code fence is unwrapped, missing fields or unknown verdicts raise `AgentError` naming the raw output, and confidence is clamped to 0–1. The judge LLM is a separate `EVAL_LLM` port (P1 settings; gateway by default). | The course's LLM-as-judge pattern with the capstone's robustness: a malformed judge reply is reported as an error, never silently turned into a pass. A separate judge model avoids self-evaluation bias (AI-19). The capstone's 10 reviewer tests are ported. | §1.12 LLM-as-judge (MATCH), defensive JSON (BEYOND); `app/agents/reviewer_agent.py::ReviewerAgent`, `_parse_verdict`, `_unwrap_code_fence`; `tests/agents/test_reviewer_agent.py` | AI-04, AI-12 |
| 14 | Reviewer personas | None | `persona_loader.load_persona` (frontmatter `name` and `model` + body) is ported unchanged. `build_reviewers()` builds one reviewer per `reviewer_*.md`; `general` is required as the fallback. Shipped personas: `general` and `grounding`. The ASPICE pack (`traceability`, `consistency`, `verifiability`) loads only when `EVAL_PERSONA_PACKS=aspice`. See §1 for the reasoning. | Adding a reviewer means adding a Markdown file, with no code change. The default set fits any document QA, and the domain reviewers stay available without confusing general users. Loader errors name the file. | §1.12 persona-driven reviewers (BEYOND); `app/agents/persona_loader.py`, `reviewer_agent.py::build_reviewers`, `personas/reviewer_*.md`; `tests/agents/test_persona_loader.py` | AI-04, AI-02 (prep) |
| 15 | Pipeline under test | n/a | `run_eval_case` calls the same `RagPipeline.answer` or LCEL engine plus `finalize_answer` that `/ai/rag/query` uses, with the evaluator's user scope. No separate test agent is kept. | A verdict describes exactly what users see, including refusals. The capstone's `TestAgent` claims to use "the same path" but re-implements retrieve → render → complete and skips citation validation, so its runs can pass answers that `/api/query` would flag. | `app/agents/test_agent.py::TestAgent.run` | AI-02, AI-04 |
| 16 | Batch evaluation | n/a | The backend loops over `cases[]` (at most `EVAL_BATCH_MAX`, default 20). It calls `POST /ai/eval/case` once per case and persists each run as soon as it returns. A failure is recorded in `eval_batch_errors` and the loop continues. Rate limits use P3's backoff on 429 instead of a fixed pause. | Kept from the capstone: one bad case never loses the others. Persisting per case means a crash or timeout keeps the finished runs. The capstone's `run_batch` sleeps 3.5 s between every case, even when nothing is rate-limited. Each case stays within one HTTP timeout. | §1.12 batch with isolated errors (BEYOND); `app/agents/manager.py::AgentManager.run_case`, `run_batch`, `BatchResult`; `tests/agents/test_manager.py::test_run_batch_continues_after_one_case_fails` | AI-02, AI-04 |
| 17 | Eval storage and human approval | n/a | SQLite tables `eval_runs(run_id, batch_id, owner_id, engine, mode, question, expected_answer, answer, sources JSON, grounded, status pending_review\|approved\|rejected, decided_by, decision_note, decided_at, created_at)` and `eval_reviews(run_id FK, judge e.g. reviewer:general or ragas, faithfulness, relevance, confidence, reasoning, metrics JSON)`. Approve and reject require knowledge_curator or system_admin. `decided_by` comes from `X-User-Id`. Only `pending_review` runs can be decided (409 otherwise). `GET /api/eval/summary` reports pass rates and mean ragas scores over **approved** runs only. | Kept from the capstone: the human signs off before a verdict counts. Fixed: the capstone took the reviewer's name from the request body (spoofable), let anyone overwrite an earlier decision, and stored all runs as one JSON file per workspace that is rewritten under an in-process lock. SQLite gives queries by status, batch and judge. | §1.12 human-approval loop (BEYOND); `app/agents/storage.py::save_run`, `update_run`; `app/agents/routes.py::_decide`, `_summarize_quality` | AI-04, BE-05 (AI-action role matrix), BE-04 |
| 18 | ragas metrics (**beyond capstone**) | None | `AnswerEvaluator` port with a `RagasEvaluator` adapter (`AI/ai/eval/ragas_adapter.py`, optional dependency). For each case it scores `faithfulness`, `answer_relevancy`, `context_precision` and `context_recall`, using the question, answer, retrieved texts and reference answer. It runs on the gateway chat and embedding keys through ragas' LangChain wrappers. Results are stored as an `eval_reviews` row with `judge=ragas`. Enabled with `metrics: ["ragas"]`. Live only; offline tests use `FakeAnswerEvaluator`. | Closes the §1.12 GAP with the taught framework (recommendation #7). The four standard metrics complement the persona judge: context_precision and context_recall measure **retrieval**, which the judge does not. AI-04 lists exactly these four. | §1.12 ragas (GAP); §2.1 #7 | AI-04 |
| 19 | Embedding cosine check (optional) | None | Optional `embedding_similarity(answer, reference)` = 1 − `scipy.spatial.distance.cosine` over `np.array` vectors from P3's `Embedder`. Stored in `metrics.cosine` when enabled. | A cheap answer-vs-reference signal with no LLM call. It is deterministic offline with `FakeEmbedder`. Not a quality gate. | §1.12 scipy cosine (GAP); §2.1 #10 | AI-04 (supporting) |
| 20 | UC-1 / UC-2 acceptance | In-process harness (backend + AI TestClients), Chroma, echo fake LLM, dense/sparse, substring assertions on v1/v2 facts, core + isolation test, `@live` variants | Same harness, rewired through P1 `AIDeps`: Qdrant in `tmp_path`, `FakeEmbedder`, and a new `make_citing_fake_llm()` that answers with the top context's sentence and its label. "Approve" goes through P4's review gate. UC-2 also checks that a filter count of `doc_id` + `version=1` in `harness_chunks` is 0, every source has `version=2`, and `grounded` and `citation_valid` are true. Adds a streaming variant (`final.answer` equals the JSON answer), an LCEL variant, and an eval smoke run with fake judges. | It proves the M1 use cases still hold on the M2 stack, including that replace still removes v1 chunks: M1 could do this, the capstone could not, and D4 keeps it. The echo fake would now fail validation, because it echoes the prompt's example labels (see §4). The capstone has no replace scenario (`test_flow.py` covers upload → query only). | M1 P6-08…P6-12; `tests/api/test_flow.py::test_upload_then_query_flow` | CORE-02, AI-16 (M1 simplification), AI-23 |

## 3. Data paths — M1 vs M2

![Phase 6 — ask path: M1 vs M2](../../../assets/phase-6-ask-path.svg)

- M1 is a straight line: `/api/ask` → `/ai/rag/query` → dense or sparse `retrieve` over Chroma → `[Dn]`/`[Kn]` context → LCEL tail → `{answer, sources}`. Whatever the model writes is returned.
- M2 adds three backend steps around the AI call: the similar-question check against SQLite `feedback_memory` before the call, the `warnings[]` attached to the response, and the auto-save when the answer comes back with `grounded=false`.
- On the AI side, retrieval becomes hybrid + rerank over Qdrant (P5, P3) and the prompt comes from the registry with delimited context (P2). After the LLM step, two new steps run: `validate_citations` and the grounding policy, which returns either the answer or a grounded refusal.
- The same path also serves `/api/ask/stream`. Tokens flow as `delta` events, and the validated result arrives in `final`, which can replace the draft. `engine=lcel` swaps only the retrieve → LLM section; validation and policy are shared.

![Phase 6 — evaluation path: M1 vs M2](../../../assets/phase-6-evaluation-path.svg)

- M1's only quality check is pytest: `questions.json` → harness → `/api/ask` → substring assertions → pass/fail. Nothing is stored, and there is no judge, no metric and no human sign-off.
- M2 adds an evaluation run started by a curator or admin through the backend. Cases are looped one by one in the backend, and each case's errors are isolated.
- For each case, the AI service runs the **real** answer pipeline, then the persona judges and, optionally, ragas and the cosine check.
- Verdicts are stored in SQLite as `pending_review`. Only runs a human has approved count in the summary. The UC pytest suite stays as the offline regression gate.

## 4. Dependencies, risks and open questions

### Depends on

- **M1 implemented first:** P6 (chain, routes, harness, core embed), P1A (roles, curation), P0 (SQLite, logging).
- **Interfaces this plan assumes from other M2 phases:**
  - **P1:**
    - `AIDeps` exposes `retriever`, `renderer`, `llm` and a separate `eval_llm`; unwired ports give a 503.
    - The ask method on `AIClient` is named `ask(user_id, body)`, as P1's MCP tool map calls it. M1's `rag_query` is renamed.
    - `AIClient` also gets an `ask_stream` built on `httpx.AsyncClient`.
    - P6 uses the fakes `FakeLLM` and `FakeRetriever`.
  - **P2:**
    - `LLM.complete(messages, *, timeout) -> str` and `LLM.stream(messages, *, timeout) -> Iterator[str]`.
    - A LangChain chat model for the LCEL engine.
    - The registry template `rag.answer` with modes (at least `general`). It renders caller-supplied labelled contexts inside a delimited data block and ends with the reminder to cite and to use the exact `NOT_FOUND` sentinel.
    - An SSE helper on the AI side and a backend relay that passes events through and lets P6 read the `final` event.
  - **P3:** a payload filter count by `doc_id` + `version` for the UC-2 assertion; core writes keep `owner_type=core`; an embedder backoff helper that the batch loop reuses.
  - **P4:** the review-gate approval keeps a single backend call that the harness can drive. M1's name was `POST /api/files/{doc_id}/approve-embedding`.
  - **P5:** `Retriever.retrieve(user_id, query, k, *, strategy="hybrid", filters=None) -> list[RetrievedChunk]`. The metadata includes `owner_type`, `doc_id`, `version`, `chunk_id`, `heading_path` and `content_type` (README contract C2), and the score is set. P5 also provides a LangChain `BaseRetriever` adapter that returns `Document`s with the same metadata.

### Risks

| Risk | Mitigation |
|---|---|
| The M1 echo fake echoes the prompt's example labels (`[D1] or [K1]`), so validation would refuse offline UC answers | Add `make_citing_fake_llm()` for UC tests. Keep the echo fake only for prompt-content assertions, run with `GROUNDING_POLICY=flag`. |
| Over-refusal: gpt-4o-mini sometimes omits a citation on a correct answer, and the answer is then refused | The P2 template ends with a reminder to cite. Track the refusal rate with eval runs (`grounded` is stored). `GROUNDING_POLICY=flag` gives a fallback. Retry: see open question 2. |
| Streamed tokens of an answer that is later refused are briefly visible | The UI renders `delta` text as a draft until `final` arrives. `final.refused=true` replaces it. Fully buffering the answer would defeat streaming. |
| The judge model grades its own answers (self-evaluation bias) | A separate `EVAL_LLM` port. Gemini can be selected when its key is present (AI-19). |
| ragas: version churn, several LLM calls per metric per case (cost and latency), needs reference answers | Pin the version and keep it optional. Run live only, with small batches. Add a reference answer to each `questions.json` case. Use the `AnswerEvaluator` port so the code can move to DeepEval (M3) without changes. |
| Batch runs exceed the HTTP timeout | `EVAL_BATCH_MAX` and per-case persistence. A queued job runs later with Celery in M3. |
| Feedback memory stores raw question and answer text | Records are per user, deleted with the user, never logged and never shown to other users. Retention: see open question 6. |
| Jaccard false positives on short questions | A minimum token count and the threshold. Embedding similarity is an M3 option. |

### Open questions for the user

1. **Default grounding policy.** This plan proposes `refuse`. Should the refused draft also be available behind a "show anyway" toggle, or stay only in feedback memory?
2. **Correction retry.** AI-08 asks for up to 2 regenerations after a failed validation, inside LangGraph. Should M2 add one plain retry on the JSON route, or leave retries to the M3 LangGraph pipeline? This plan assumes no retry in M2.
3. **Who approves verdicts.** This plan uses knowledge_curator or system_admin. May the user who triggered a run approve it, or is a second person required, mirroring X9?
4. **Golden set size.** M2 extends the Falcon v1/v2 + glossary set: 6 questions with reference answers and expected `doc_id`s. AI-04 asks for 50+ pairs across domains. Build that now or in M3?
5. **ASPICE persona pack.** Ship it as an optional pack (as proposed) or drop it from the repository?
6. **Feedback memory scope and retention.** Should curators see aggregated `not_helpful` records that cite core (`[Kn]`) chunks, to find weak core documents? What is the retention period?
7. **Evaluation scope.** Should a curator's run evaluate core-only retrieval (`owner_type=core`) or the curator's own scope (user + core, as proposed)?

### Milestone 3 next steps

- Rebuild the answer path as a LangGraph graph (AI-01), with a validate → regenerate edge for citations (AI-08) and an output-guardrail node (AI-12: PII filter).
- Run reviewers in parallel with LangGraph `Send` and add a human-review gate node (AI-02).
- Add a DeepEval suite (hallucination, bias, toxicity) and a CI regression gate on ragas thresholds (AI-04). Add LangSmith tracing and evaluators.
- Use structured output (`AnswerModel` via `.with_structured_output`) and citation-confidence levels (AI-06, AI-08). Add `[Wn]` labels for web sources (AI-18).
- Run batch evaluation as a Celery job, and move the feedback and eval tables to PostgreSQL with RLS.
- Use feedback memory as a retrieval or rerank signal, not only as a warning.
