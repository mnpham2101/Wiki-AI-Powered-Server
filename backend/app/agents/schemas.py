"""Wire format of the agent evaluation API (TASK-405/503)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class SourceOut(BaseModel):
    label: int
    source_filename: str
    heading_path: str
    chunk_type: str
    text: str


class ReviewOut(BaseModel):
    mode: str
    faithfulness: str
    relevance: str
    confidence: float
    reasoning: str


class AgentRunRequest(BaseModel):
    workspace_id: str
    question: str = Field(min_length=1)
    process_id: str = ""
    mode: str = "general"
    expected_answer: str = ""
    review_modes: list[str] | None = None  # default: review with `mode` only


class AgentRunResponse(BaseModel):
    run_id: str
    workspace_id: str
    process_id: str
    question: str
    expected_answer: str
    answer: str
    sources: list[SourceOut]
    reviews: list[ReviewOut]
    status: str
    created_at: str
    reviewer: str = ""
    decision_note: str = ""
    decided_at: str = ""


class BatchCaseIn(BaseModel):
    question: str = Field(min_length=1)
    process_id: str = ""
    mode: str = "general"
    expected_answer: str = ""
    review_modes: list[str] | None = None


class AgentRunBatchRequest(BaseModel):
    workspace_id: str
    cases: list[BatchCaseIn] = Field(min_length=1)


class BatchErrorOut(BaseModel):
    question: str
    message: str


class AgentRunBatchResponse(BaseModel):
    runs: list[AgentRunResponse]
    errors: list[BatchErrorOut]


class DecisionRequest(BaseModel):
    workspace_id: str
    reviewer: str = Field(min_length=1)
    note: str = ""


class QualityMetricSummary(BaseModel):
    total_reviews: int = 0
    faithfulness_passes: int = 0
    relevance_passes: int = 0
    faithfulness_pass_rate: float = 0.0
    relevance_pass_rate: float = 0.0


class ModeQualitySummary(QualityMetricSummary):
    runs: int = 0


class AgentRunSummaryResponse(BaseModel):
    workspace_id: str
    approved_runs: int = 0
    overall: QualityMetricSummary
    modes: dict[str, ModeQualitySummary] = {}
