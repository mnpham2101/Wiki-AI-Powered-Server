"""Agent evaluation API (TASK-405/503): run a test question through the real
RAG pipeline, get an LLM-judge verdict, and let a human approve or reject it.

Self-contained: it reuses `deps.retriever` / `deps.renderer` / `deps.llm`,
already wired by `app.api.defaults` for `/api/query`, so wiring this feature
in needs no change to `app.api.deps` or `app.api.defaults` - only the two
lines in `app.api.app` that mount `router`.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone

from fastapi import APIRouter, Request

from app.api import storage
from app.api.errors import ApiError
from app.api.routes_files import check_ids

from .manager import AgentManager, BatchCase
from .models import AgentError, AgentRun
from .reviewer_agent import build_reviewers
from .schemas import (AgentRunBatchRequest, AgentRunBatchResponse, AgentRunRequest, AgentRunResponse,
                       AgentRunSummaryResponse, BatchErrorOut, DecisionRequest, ModeQualitySummary,
                       QualityMetricSummary)
from .storage import get_run, list_runs, update_run
from .test_agent import TestAgent

router = APIRouter()


def _manager(request: Request) -> AgentManager:
    cached = getattr(request.app.state, "agent_manager", None)
    if cached is not None:
        return cached
    deps = request.app.state.deps
    if deps.retriever is None or deps.renderer is None or deps.llm is None:
        raise ApiError(503, "agents_not_configured", "Retrieval, prompts or the LLM are not wired yet.")
    manager = AgentManager(
        TestAgent(deps.retriever, deps.renderer, deps.llm),
        build_reviewers(deps.llm),
        deps.settings.data_dir,
    )
    request.app.state.agent_manager = manager
    return manager


@router.get("/api/agent-runs/review-modes", response_model=list[str])
def list_review_modes(request: Request) -> list[str]:
    """Every ASPICE mode with a registered specialist reviewer - lets a
    caller build `review_modes` for a full multi-specialist audit without
    hardcoding the list."""
    return _manager(request).review_modes


def _to_response(run: AgentRun) -> AgentRunResponse:
    return AgentRunResponse(**asdict(run))


def _require_workspace(request: Request, workspace_id: str) -> None:
    deps = request.app.state.deps
    if not storage.list_files(deps.settings, workspace_id):
        raise ApiError(404, "workspace_not_found", f"Workspace {workspace_id!r} has no indexed documents.")


@router.post("/api/agent-runs", response_model=AgentRunResponse)
def create_run(request: Request, body: AgentRunRequest) -> AgentRunResponse:
    process_id = check_ids(body.workspace_id, body.process_id)
    manager = _manager(request)
    _require_workspace(request, body.workspace_id)
    try:
        run = manager.run_case(
            body.workspace_id, body.question, process_id=process_id,
            mode=body.mode, expected_answer=body.expected_answer, review_modes=body.review_modes,
        )
    except AgentError as exc:
        raise ApiError(502, "agent_run_failed", str(exc)) from exc
    return _to_response(run)


@router.post("/api/agent-runs/batch", response_model=AgentRunBatchResponse)
def create_batch(request: Request, body: AgentRunBatchRequest) -> AgentRunBatchResponse:
    check_ids(body.workspace_id)
    manager = _manager(request)
    _require_workspace(request, body.workspace_id)
    cases = [BatchCase(question=c.question, process_id=c.process_id, mode=c.mode,
                        expected_answer=c.expected_answer,
                        review_modes=tuple(c.review_modes) if c.review_modes else None) for c in body.cases]
    result = manager.run_batch(body.workspace_id, cases)
    return AgentRunBatchResponse(
        runs=[_to_response(r) for r in result.runs],
        errors=[BatchErrorOut(question=e.case.question, message=e.message) for e in result.errors],
    )


@router.get("/api/agent-runs", response_model=list[AgentRunResponse])
def list_agent_runs(request: Request, workspace_id: str, status: str | None = None) -> list[AgentRunResponse]:
    check_ids(workspace_id)
    deps = request.app.state.deps
    runs = list_runs(deps.settings.data_dir, workspace_id)
    if status:
        runs = [r for r in runs if r.status == status]
    return [_to_response(r) for r in runs]


@router.get("/api/agent-runs/summary", response_model=AgentRunSummaryResponse)
def get_agent_run_summary(request: Request, workspace_id: str) -> AgentRunSummaryResponse:
    check_ids(workspace_id)
    deps = request.app.state.deps
    runs = [r for r in list_runs(deps.settings.data_dir, workspace_id) if r.status == "approved"]
    overall, modes = _summarize_quality(runs)
    return AgentRunSummaryResponse(
        workspace_id=workspace_id,
        approved_runs=len(runs),
        overall=overall,
        modes=modes,
    )


@router.get("/api/agent-runs/{run_id}", response_model=AgentRunResponse)
def get_agent_run(request: Request, run_id: str, workspace_id: str) -> AgentRunResponse:
    check_ids(workspace_id)
    deps = request.app.state.deps
    run = get_run(deps.settings.data_dir, workspace_id, run_id)
    if run is None:
        raise ApiError(404, "run_not_found", f"No agent run {run_id!r} in workspace {workspace_id!r}.")
    return _to_response(run)


def _decide(request: Request, run_id: str, body: DecisionRequest, *, status: str) -> AgentRunResponse:
    check_ids(body.workspace_id)
    deps = request.app.state.deps
    updated = update_run(
        deps.settings.data_dir, body.workspace_id, run_id, status=status,
        reviewer=body.reviewer, decision_note=body.note,
        decided_at=datetime.now(timezone.utc).isoformat(),
    )
    if updated is None:
        raise ApiError(404, "run_not_found", f"No agent run {run_id!r} in workspace {body.workspace_id!r}.")
    return _to_response(updated)


def _summarize_quality(runs: list[AgentRun]) -> tuple[QualityMetricSummary, dict[str, ModeQualitySummary]]:
    mode_stats: dict[str, ModeQualitySummary] = {}
    total_reviews = 0
    faithfulness_passes = 0
    relevance_passes = 0

    for run in runs:
        seen_modes: set[str] = set()
        for review in run.reviews:
            total_reviews += 1
            if review.faithfulness == "pass":
                faithfulness_passes += 1
            if review.relevance == "pass":
                relevance_passes += 1

            mode_entry = mode_stats.setdefault(review.mode, ModeQualitySummary(mode=review.mode, total_reviews=0,
                                                                             faithfulness_passes=0,
                                                                             relevance_passes=0,
                                                                             faithfulness_pass_rate=0.0,
                                                                             relevance_pass_rate=0.0,
                                                                             runs=0))
            mode_entry.total_reviews += 1
            if review.faithfulness == "pass":
                mode_entry.faithfulness_passes += 1
            if review.relevance == "pass":
                mode_entry.relevance_passes += 1
            if review.mode not in seen_modes:
                mode_entry.runs += 1
                seen_modes.add(review.mode)

    overall = QualityMetricSummary(
        total_reviews=total_reviews,
        faithfulness_passes=faithfulness_passes,
        relevance_passes=relevance_passes,
        faithfulness_pass_rate=(faithfulness_passes / total_reviews) if total_reviews else 0.0,
        relevance_pass_rate=(relevance_passes / total_reviews) if total_reviews else 0.0,
    )

    for name, stats in mode_stats.items():
        stats.faithfulness_pass_rate = (stats.faithfulness_passes / stats.total_reviews) if stats.total_reviews else 0.0
        stats.relevance_pass_rate = (stats.relevance_passes / stats.total_reviews) if stats.total_reviews else 0.0

    return overall, mode_stats


@router.post("/api/agent-runs/{run_id}/approve", response_model=AgentRunResponse)
def approve_run(request: Request, run_id: str, body: DecisionRequest) -> AgentRunResponse:
    return _decide(request, run_id, body, status="approved")


@router.post("/api/agent-runs/{run_id}/reject", response_model=AgentRunResponse)
def reject_run(request: Request, run_id: str, body: DecisionRequest) -> AgentRunResponse:
    return _decide(request, run_id, body, status="rejected")
