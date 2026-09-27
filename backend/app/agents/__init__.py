"""Agent evaluation layer (TASK-405/503).

A Test Agent runs a question through the real RAG pipeline (the same
retrieve -> render -> complete path as `POST /api/query`); one or more
Reviewer Agents (LLM judges, one persona per ASPICE mode - general,
traceability, consistency, verifiability) score the answer's faithfulness
and relevance; a human then approves or rejects each verdict. The Agent
Manager holds every registered Reviewer Agent, orchestrates Test Agent ->
Reviewer Agent(s), and persists every run for that review.

Public API: `AgentManager`, `TestAgent`, `ReviewerAgent`, `build_reviewers`,
`AgentRun`, `ReviewResult`, `AgentError`.
"""
from .manager import AgentManager, BatchCase, BatchError, BatchResult
from .models import AgentError, AgentRun, ReviewResult, SourceRef
from .reviewer_agent import ReviewerAgent, build_reviewers
from .test_agent import TestAgent

__all__ = [
    "AgentManager",
    "BatchCase",
    "BatchError",
    "BatchResult",
    "AgentError",
    "AgentRun",
    "ReviewResult",
    "SourceRef",
    "ReviewerAgent",
    "build_reviewers",
    "TestAgent",
]
