# Phase 1B — Manual Smoke Tests

Milestone 1 · Plan: [phase-1b-ai-connection-chat.md](phase-1b-ai-connection-chat.md)

Three tests that confirm the web app reaches the backend, the AI service and the **real LLM gateway**. Time: about 5 minutes. Run them **in order**.

| # | Test | Req |
|---|---|---|
| 1 | An unknown user cannot sign in | M1-R06 |
| 2 | A question gets an answer from the model | M1-R05 |
| 3 | Another user does not see that knowledge | M1-R06 |

**Not tested here:** the web app asks each question on its own, so multi-turn chat sessions (`/api/chat`), session privacy and budget errors cannot be checked by hand. The automated tests cover them (`test_chat_session.py`, `test_session_store.py`, `test_routes_chat.py`, `test_llm_errors.py`).

---

## Setup

Environment, terminals and shells: [AI-Harness README](../../../../README.md#activate-the-virtual-environment).

Follow [Before a manual test](manual-test-setup.md#before-a-manual-test). Then sign in as `admin` → **Admin** → **Users** and add `alice` and `bob`, both **Editor**.

## Test 1 — An unknown user cannot sign in

1. Sign out. Enter the User ID `ghost` and sign in.

**Expect**
- **Screen**: sign-in is refused with a message.
- **Backend log**: `event=auth.unknown_user user=ghost`.

## Test 2 — A question gets an answer from the model

1. Sign in as **alice** → **Profile** → **Materials**.
2. Upload `AI-Harness/AI/tests/test-assets/p4-vectorstore/alice/greenhouse-policy-v1.md` and click **Approve for embedding**.
3. Ask "Who is the irrigation manager of the Lumen Greenhouse?"

**Expect**
- **Screen**: the answer names **Orin Castellano**, tagged `[D1]`.
- **Backend log**: `event=ask.answered user=alice sources=1`.
- **AI log**: `event=rag.query user=alice ...`, `event=retrieve.done ... results=1`, `event=rag.answer user=alice sources=1 ...` with a `preview` of the answer.

## Test 3 — Another user does not see that knowledge

1. Sign out. Sign in as **bob** and ask the same question.

**Expect**
- **Screen**: `I don't know based on the provided documents.`
- **AI log**: `event=rag.answer user=bob sources=0 reason=no_context`. The model is not called.

---

## Clean-up

Follow [After a manual test](manual-test-setup.md#after-a-manual-test).
