from __future__ import annotations

from app.agents.manager import AgentManager, BatchCase
from app.agents.models import AgentError, ReviewResult
from app.agents.storage import list_runs


class _StubTestAgent:
    def __init__(self, answer="answer", sources=(), error: Exception | None = None):
        self.answer, self.sources, self.error = answer, list(sources), error
        self.calls: list[tuple] = []

    def run(self, workspace_id, question, *, process_id="", mode="general", k=None):
        self.calls.append((workspace_id, question, process_id, mode))
        if self.error:
            raise self.error
        return self.answer, self.sources


class _StubReviewer:
    def __init__(self, result: ReviewResult | None = None, error: Exception | None = None):
        self.result = result or ReviewResult(faithfulness="pass", relevance="pass", confidence=1.0, reasoning="ok")
        self.error = error
        self.calls: list[tuple] = []

    def review(self, question, sources, answer, expected_answer=""):
        self.calls.append((question, list(sources), answer, expected_answer))
        if self.error:
            raise self.error
        return self.result


def test_run_case_orchestrates_test_then_review_and_persists(tmp_path):
    test_agent = _StubTestAgent(answer="42")
    reviewer = _StubReviewer()
    manager = AgentManager(test_agent, reviewer, tmp_path)

    run = manager.run_case("ws", "What is the answer?", expected_answer="42")

    assert run.answer == "42" and run.status == "pending_review"
    assert reviewer.calls[0][2] == "42" and reviewer.calls[0][3] == "42"
    stored = list_runs(tmp_path, "ws")
    assert len(stored) == 1 and stored[0].run_id == run.run_id


def test_run_case_propagates_test_agent_failure(tmp_path):
    import pytest

    manager = AgentManager(_StubTestAgent(error=AgentError("pipeline down")), _StubReviewer(), tmp_path)
    with pytest.raises(AgentError, match="pipeline down"):
        manager.run_case("ws", "q")
    assert list_runs(tmp_path, "ws") == []  # nothing half-written


def test_run_batch_continues_after_one_case_fails(tmp_path):
    manager = AgentManager(_StubTestAgent(), _StubReviewer(), tmp_path)

    def flaky_run(workspace_id, question, **kw):
        if question == "bad":
            raise AgentError("boom")
        return "ok", []

    manager._test_agent.run = flaky_run  # type: ignore[method-assign]

    result = manager.run_batch(
        "ws", [BatchCase(question="good1"), BatchCase(question="bad"), BatchCase(question="good2")]
    )

    assert [r.question for r in result.runs] == ["good1", "good2"]
    assert len(result.errors) == 1
    assert result.errors[0].case.question == "bad" and "boom" in result.errors[0].message
    assert {r.question for r in list_runs(tmp_path, "ws")} == {"good1", "good2"}
