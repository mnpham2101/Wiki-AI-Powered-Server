"""Agent Manager (TASK-405/503): runs Test Agent -> one or more Reviewer
Agents for one question or a whole batch, and persists every run for human
approve/reject.

`reviewers` is a mode -> ReviewerAgent map (see `build_reviewers()`), not a
single agent: a BA covers several ASPICE areas (general, traceability,
consistency, verifiability, and any future one), so the manager was written
to hold N of them from the start rather than be widened later.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .models import AgentError, AgentRun
from .reviewer_agent import DEFAULT_REVIEW_MODE, ReviewerAgent
from .storage import save_run
from .test_agent import TestAgent

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class BatchCase:
    """One row of a batch evaluation run."""
    question: str
    process_id: str = ""
    mode: str = "general"
    expected_answer: str = ""
    review_modes: tuple[str, ...] | None = None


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
    def __init__(
        self,
        test_agent: TestAgent,
        reviewers: dict[str, ReviewerAgent],
        data_dir: Path,
        *,
        batch_delay_s: float = 3.5,  # Thời gian chờ giữa các test case trong batch để tránh lỗi 429
    ) -> None:
        if DEFAULT_REVIEW_MODE not in reviewers:
            raise AgentError(f"no {DEFAULT_REVIEW_MODE!r} reviewer registered; it is the required fallback")
        self._test_agent = test_agent
        self._reviewers = dict(reviewers)
        self._data_dir = data_dir
        self._batch_delay_s = batch_delay_s

    @property
    def review_modes(self) -> list[str]:
        """Every ASPICE mode with a registered reviewer, for API discovery."""
        return sorted(self._reviewers)

    def _reviewer(self, mode: str) -> ReviewerAgent:
        """The reviewer for `mode`, or the required `general` fallback if
        no specialist is registered for it - a request naming an unknown
        mode still gets reviewed, just not by a specialist."""
        return self._reviewers.get(mode, self._reviewers[DEFAULT_REVIEW_MODE])

    def run_case(
        self,
        workspace_id: str,
        question: str,
        *,
        process_id: str = "",
        mode: str = "general",
        expected_answer: str = "",
        review_modes: list[str] | tuple[str, ...] | None = None,
    ) -> AgentRun:
        """Run one question end to end and persist it as `pending_review`.

        By default the answer is reviewed by the one specialist matching
        `mode` (the same mode the answer was generated in) - the natural,
        same-cost default. Pass `review_modes` to run several specialists
        over the same answer for a fuller audit."""
        run_id = uuid.uuid4().hex
        log.info("Running case [id=%s] workspace=%s mode=%s question=%r", run_id, workspace_id, mode, question[:60])

        answer, sources = self._test_agent.run(workspace_id, question, process_id=process_id, mode=mode)

        modes_to_run = list(review_modes) if review_modes else [mode]
        
        reviews = []
        for m in modes_to_run:
            reviewer = self._reviewer(m)
            review_result = reviewer.review(question, sources, answer, expected_answer)
            reviews.append(review_result)

        run = AgentRun(
            run_id=run_id,
            workspace_id=workspace_id,
            process_id=process_id,
            question=question,
            expected_answer=expected_answer,
            answer=answer,
            sources=sources,
            reviews=reviews,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        save_run(self._data_dir, run)
        log.info("Completed case [id=%s] with %d reviews and saved to disk", run_id, len(reviews))
        return run

    def run_batch(self, workspace_id: str, cases: Sequence[BatchCase]) -> BatchResult:
        """Run every case in order; one case's failure is recorded in
        `BatchResult.errors` and does not stop the rest from being attempted."""
        runs: list[AgentRun] = []
        errors: list[BatchError] = []
        total = len(cases)

        log.info("Starting batch evaluation for %d test cases in workspace=%s", total, workspace_id)

        for idx, case in enumerate(cases, start=1):
            log.info("Processing batch case %d/%d: %r", idx, total, case.question[:60])
            try:
                run = self.run_case(
                    workspace_id,
                    case.question,
                    process_id=case.process_id,
                    mode=case.mode,
                    expected_answer=case.expected_answer,
                    review_modes=case.review_modes,
                )
                runs.append(run)
            except Exception as exc: 
                log.exception("Failed to run batch case %d/%d: %s", idx, total, exc)
                errors.append(BatchError(case=case, message=str(exc)))

            if idx < total and self._batch_delay_s > 0:
                time.sleep(self._batch_delay_s)

        log.info("Batch finished: %d succeeded, %d failed", len(runs), len(errors))
        return BatchResult(runs=runs, errors=errors)