"""Chat session and feedback-memory helpers for the RAG UI.

This keeps memory in a small JSON store under the workspace data directory and
remains lightweight enough to work with the current project architecture.
It does not retrain the model; it stores structured feedback that can later be
used to improve retrieval/ranking or prompt tuning.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Request

from .errors import ApiError
from .routes_files import check_ids
from .schemas import ChatSessionCreateRequest, ChatSessionResponse, FeedbackMemoryEntry, FeedbackMemoryRequest

router = APIRouter()


def _chat_sessions_path(settings) -> Path:
    return settings.data_dir / "chat_sessions.json"


def _feedback_memory_path(settings) -> Path:
    return settings.data_dir / "feedback_memory.json"


def _read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (TypeError, ValueError, json.JSONDecodeError):
        return default


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _normalize_question(value: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (value or "").lower())


def _question_similarity(left: str, right: str) -> float:
    left_tokens = _normalize_question(left)
    right_tokens = _normalize_question(right)
    if not left_tokens or not right_tokens:
        return 0.0
    left_set = set(left_tokens)
    right_set = set(right_tokens)
    overlap = len(left_set & right_set)
    union = len(left_set | right_set)
    jaccard = overlap / union if union else 0.0
    exact_phrase = 1.0 if (left.lower() in right.lower()) or (right.lower() in left.lower()) else 0.0
    return max(jaccard, 0.0) * 0.7 + exact_phrase * 0.3


def _source_overlap_score(source_labels: list[int], record_labels: list[int]) -> float:
    if not source_labels or not record_labels:
        return 0.0
    overlap = len(set(source_labels) & set(record_labels))
    return overlap / max(1, len(set(source_labels) | set(record_labels)))


def save_feedback_memory_record(settings, workspace_id: str, session_id: str | None, question: str, answer: str, feedback: str = "helpful", comment: str = "", source_labels: list[int] | None = None) -> FeedbackMemoryEntry:
    record = {
        "workspace_id": workspace_id,
        "session_id": session_id or "anonymous",
        "question": question.strip(),
        "answer": answer.strip(),
        "feedback": feedback,
        "comment": comment.strip(),
        "source_labels": list(source_labels or []),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    memory = _read_json(_feedback_memory_path(settings), [])
    if not isinstance(memory, list):
        memory = []
    memory.append(record)
    _write_json(_feedback_memory_path(settings), memory)
    return FeedbackMemoryEntry(**record)


@router.post("/api/chat-sessions/new", response_model=ChatSessionResponse)
def create_chat_session(request: Request, body: ChatSessionCreateRequest) -> ChatSessionResponse:
    check_ids(body.workspace_id)
    settings = request.app.state.deps.settings
    session_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc).isoformat()
    item = {"workspace_id": body.workspace_id, "session_id": session_id, "created_at": now, "message_count": 0}
    sessions = _read_json(_chat_sessions_path(settings), [])
    if not isinstance(sessions, list):
        sessions = []
    sessions.append(item)
    _write_json(_chat_sessions_path(settings), sessions)
    return ChatSessionResponse(**item)


@router.get("/api/chat-sessions", response_model=list[ChatSessionResponse])
def list_chat_sessions(request: Request, workspace_id: str) -> list[ChatSessionResponse]:
    check_ids(workspace_id)
    settings = request.app.state.deps.settings
    sessions = _read_json(_chat_sessions_path(settings), [])
    items = [session for session in sessions if session.get("workspace_id") == workspace_id]
    return [ChatSessionResponse(**item) for item in items]


@router.post("/api/feedback-memory", response_model=FeedbackMemoryEntry)
def save_feedback_memory(request: Request, body: FeedbackMemoryRequest) -> FeedbackMemoryEntry:
    check_ids(body.workspace_id)
    if not body.question.strip() or not body.answer.strip():
        raise ApiError(400, "invalid_feedback", "question and answer are required.")

    settings = request.app.state.deps.settings
    return save_feedback_memory_record(
        settings,
        body.workspace_id,
        body.session_id,
        body.question,
        body.answer,
        body.feedback,
        body.comment,
        body.source_labels,
    )


@router.get("/api/feedback-memory", response_model=list[FeedbackMemoryEntry])
def list_feedback_memory(request: Request, workspace_id: str) -> list[FeedbackMemoryEntry]:
    check_ids(workspace_id)
    settings = request.app.state.deps.settings
    memory = _read_json(_feedback_memory_path(settings), [])
    if not isinstance(memory, list):
        return []
    return [FeedbackMemoryEntry(**item) for item in memory if item.get("workspace_id") == workspace_id]


@router.get("/api/feedback-memory/similar", response_model=list[FeedbackMemoryEntry])
def suggest_similar_feedback_memory(request: Request, workspace_id: str, question: str, limit: int = 5) -> list[FeedbackMemoryEntry]:
    check_ids(workspace_id)
    if not question.strip():
        return []

    settings = request.app.state.deps.settings
    memory = _read_json(_feedback_memory_path(settings), [])
    if not isinstance(memory, list):
        return []

    ranked = []
    for item in memory:
        if not isinstance(item, dict) or item.get("workspace_id") != workspace_id:
            continue
        score = _question_similarity(question, str(item.get("question", "")))
        if score > 0:
            ranked.append((score, item))

    ranked.sort(key=lambda pair: (pair[0], pair[1].get("created_at", "")), reverse=True)
    return [FeedbackMemoryEntry(**item) for _, item in ranked[: max(1, min(20, limit))]]
