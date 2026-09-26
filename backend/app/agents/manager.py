"""Agent Manager (TASK-405/503): runs Test Agent -> Reviewer Agent for one
question or a whole batch, and persists every run for human approve/reject.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .models import AgentError, AgentRun
from .reviewer_agent import ReviewerAgent
from .storage import save_run
from .test_agent import TestAgent


@dataclass(frozen=True)
class BatchCase:
    """One row of a batch evaluation run."""
    question: str
    process_id: str = ""
    mode: str = "general"
    expected_answer: str = ""


@dataclass(frozen=True)
class BatchError:
    case: BatchCase
    message: str


@dataclass(frozen=True)
class BatchResult:
    """A batch's completed runs and the cases that failed, kept apart so one
    bad question (a flaky LLM call, a malformed judge response) never loses
    the results already produced for the rest of the set."""
    runs: list[AgentRun]
    errors: list[BatchError]


class AgentManager:
    def __init__(self, test_agent: TestAgent, reviewer_agent: ReviewerAgent, data_dir: Path) -> None:
        self._test_agent, self._reviewer_agent, self._data_dir = test_agent, reviewer_agent, data_dir

    def run_case(
        self, workspace_id: str, question: str, *,
        process_id: str = "", mode: str = "general", expected_answer: str = "",
    ) -> AgentRun:
        """Run one question end to end and persist it as `pending_review`."""
        answer, sources = self._test_agent.run(workspace_id, question, process_id=process_id, mode=mode)
        review = self._reviewer_agent.review(question, sources, answer, expected_answer)
        run = AgentRun(
            run_id=uuid.uuid4().hex, workspace_id=workspace_id, process_id=process_id,
            question=question, expected_answer=expected_answer, answer=answer, sources=sources,
            review=review, created_at=datetime.now(timezone.utc).isoformat(),
        )
        save_run(self._data_dir, run)
        return run

    def run_batch(self, workspace_id: str, cases: list[BatchCase]) -> BatchResult:
        """Run every case in order; one case's failure is recorded in
        `BatchResult.errors` and does not stop the rest from being attempted."""
        runs: list[AgentRun] = []
        errors: list[BatchError] = []
        for case in cases:
            try:
                runs.append(self.run_case(
                    workspace_id, case.question, process_id=case.process_id,
                    mode=case.mode, expected_answer=case.expected_answer,
                ))
            except AgentError as exc:
                errors.append(BatchError(case=case, message=str(exc)))
        return BatchResult(runs=runs, errors=errors)
