"""Agent evaluation layer (TASK-405/503).

A Test Agent runs a question through the real RAG pipeline (the same
retrieve -> render -> complete path as `POST /api/query`); a Reviewer Agent
(an LLM judge, persona-driven) scores the answer's faithfulness and
relevance; a human then approves or rejects the verdict. The Agent Manager
orchestrates the two and persists every run for that review.

Public API: `AgentManager`, `TestAgent`, `ReviewerAgent`, `AgentRun`, `AgentError`.
"""
from .manager import AgentManager
from .models import AgentError, AgentRun, ReviewResult, SourceRef
from .reviewer_agent import ReviewerAgent
from .test_agent import TestAgent

__all__ = [
    "AgentManager",
    "AgentError",
    "AgentRun",
    "ReviewResult",
    "SourceRef",
    "ReviewerAgent",
    "TestAgent",
]
