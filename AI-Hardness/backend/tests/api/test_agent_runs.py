"""HTTP-level tests for the agent evaluation API (TASK-405/503): create,
list, fetch, approve/reject a run through the real app wiring, on fakes."""
from __future__ import annotations

from .fakes import FakeRenderer, FakeRetriever, make_chunk

VERDICT_JSON = '{"faithfulness":"pass","relevance":"pass","confidence":0.9,"reasoning":"Grounded and relevant."}'


class _SequenceLLM:
    """Returns each answer in order, one per call. The RAG answer call and
    the reviewer's judge call need different content, unlike `FakeLLM`
    (tests/api/fakes.py), which always returns one fixed string."""

    def __init__(self, answers):
        self._answers = list(answers)
        self.calls: list[tuple] = []

    def complete(self, messages, *, timeout):
        self.calls.append((list(messages), timeout))
        return self._answers.pop(0)


def _rig(make_client, seed_workspace, chunks=None, llm=None, ws="demo"):
    chunks = [make_chunk(1)] if chunks is None else chunks
    ports = dict(retriever=FakeRetriever(chunks), renderer=FakeRenderer(), llm=llm)
    if ws:
        seed_workspace(ws)
    return make_client(**ports), ports


def test_create_run_end_to_end_returns_pending_review(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM(["The answer [1].", VERDICT_JSON]))
    r = client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "What limits?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["answer"] == "The answer [1]."
    assert body["status"] == "pending_review"
    assert body["reviews"] == [{"mode": "general", "faithfulness": "pass", "relevance": "pass",
                                 "confidence": 0.9, "reasoning": "Grounded and relevant."}]
    assert len(body["sources"]) == 1 and body["sources"][0]["label"] == 1


def test_review_modes_lists_every_registered_specialist(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM([]))
    r = client.get("/api/agent-runs/review-modes")
    assert r.status_code == 200
    assert set(r.json()) == {"general", "traceability", "consistency", "verifiability"}


def test_create_run_with_traceability_mode_uses_the_traceability_specialist(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM(["The answer [1].", VERDICT_JSON]))
    r = client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q", "mode": "traceability"})
    assert r.status_code == 200, r.text
    assert r.json()["reviews"][0]["mode"] == "traceability"


def test_create_run_with_explicit_review_modes_runs_every_one(make_client, seed_workspace):
    verdict = lambda mode: f'{{"faithfulness":"pass","relevance":"pass","confidence":0.8,"reasoning":"{mode}"}}'
    llm = _SequenceLLM(["The answer [1].", verdict("g"), verdict("t"), verdict("c")])
    client, _ = _rig(make_client, seed_workspace, llm=llm)
    r = client.post("/api/agent-runs", json={
        "workspace_id": "demo", "question": "q",
        "review_modes": ["general", "traceability", "consistency"],
    })
    assert r.status_code == 200, r.text
    modes = [rv["mode"] for rv in r.json()["reviews"]]
    assert modes == ["general", "traceability", "consistency"]


def test_create_run_persists_so_it_can_be_listed_and_fetched(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM(["ans", VERDICT_JSON]))
    created = client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q"}).json()

    listed = client.get("/api/agent-runs", params={"workspace_id": "demo"}).json()
    assert len(listed) == 1 and listed[0]["run_id"] == created["run_id"]

    fetched = client.get(f"/api/agent-runs/{created['run_id']}", params={"workspace_id": "demo"}).json()
    assert fetched == created


def test_list_filters_by_status(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM(["ans", VERDICT_JSON]))
    client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q"})

    assert len(client.get("/api/agent-runs", params={"workspace_id": "demo", "status": "pending_review"}).json()) == 1
    assert client.get("/api/agent-runs", params={"workspace_id": "demo", "status": "approved"}).json() == []


def test_quality_summary_aggregates_approved_reviews(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM([
        "ans1", '{"faithfulness":"pass","relevance":"pass","confidence":0.9,"reasoning":"ok"}',
        "ans2", '{"faithfulness":"fail","relevance":"pass","confidence":0.6,"reasoning":"weak"}',
    ]))
    first = client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q1"}).json()
    second = client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q2"}).json()
    client.post(f"/api/agent-runs/{first['run_id']}/approve", json={"workspace_id": "demo", "reviewer": "lead"})
    client.post(f"/api/agent-runs/{second['run_id']}/approve", json={"workspace_id": "demo", "reviewer": "lead"})

    summary = client.get("/api/agent-runs/summary", params={"workspace_id": "demo"}).json()
    assert summary["approved_runs"] == 2
    assert summary["overall"]["faithfulness_pass_rate"] == 0.5
    assert summary["overall"]["relevance_pass_rate"] == 1.0
    assert summary["modes"]["general"]["runs"] == 2


def test_quality_summary_when_no_approved_runs_returns_zeroes(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM(["ans", VERDICT_JSON]))
    client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q"})

    summary = client.get("/api/agent-runs/summary", params={"workspace_id": "demo"}).json()
    assert summary["approved_runs"] == 0
    assert summary["overall"]["faithfulness_pass_rate"] == 0.0
    assert summary["overall"]["relevance_pass_rate"] == 0.0
    assert summary["modes"] == {}


def test_approve_sets_status_reviewer_and_note(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM(["ans", VERDICT_JSON]))
    run_id = client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q"}).json()["run_id"]

    r = client.post(f"/api/agent-runs/{run_id}/approve",
                     json={"workspace_id": "demo", "reviewer": "giang", "note": "checked against SWE.1"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "approved" and body["reviewer"] == "giang" and body["decision_note"] == "checked against SWE.1"
    assert body["decided_at"]


def test_reject_sets_status(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM(["ans", VERDICT_JSON]))
    run_id = client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q"}).json()["run_id"]

    r = client.post(f"/api/agent-runs/{run_id}/reject", json={"workspace_id": "demo", "reviewer": "giang"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"


def test_decide_unknown_run_is_404(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=_SequenceLLM([]))
    r = client.post("/api/agent-runs/doesnotexist/approve", json={"workspace_id": "demo", "reviewer": "giang"})
    assert r.status_code == 404


def test_batch_runs_every_case_and_isolates_a_failing_one(make_client, seed_workspace):
    llm = _SequenceLLM(["ans1", VERDICT_JSON, "ans2", "not json at all", "ans3", VERDICT_JSON])
    client, _ = _rig(make_client, seed_workspace, llm=llm)
    r = client.post("/api/agent-runs/batch", json={
        "workspace_id": "demo",
        "cases": [{"question": "q1"}, {"question": "q2"}, {"question": "q3"}],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert [run["question"] for run in body["runs"]] == ["q1", "q3"]
    assert len(body["errors"]) == 1 and body["errors"][0]["question"] == "q2"


def test_no_evidence_question_still_gets_reviewed(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, chunks=[], llm=_SequenceLLM([VERDICT_JSON]))
    r = client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q"})
    assert r.status_code == 200
    body = r.json()
    assert body["sources"] == [] and "no relevant information" in body["answer"].lower()


def test_workspace_without_documents_is_404(make_client):
    client, _ = _rig(make_client, seed_workspace=lambda *_: None, llm=_SequenceLLM([]), ws=None)
    r = client.post("/api/agent-runs", json={"workspace_id": "empty", "question": "q"})
    assert r.status_code == 404


def test_agents_not_configured_when_ports_missing(make_client):
    client = make_client()
    r = client.post("/api/agent-runs", json={"workspace_id": "demo", "question": "q"})
    assert r.status_code == 503
