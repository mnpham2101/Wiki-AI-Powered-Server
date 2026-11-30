"""Reviewer Agent (TASK-405/503): an LLM judge for faithfulness and
relevance, persona-driven. One instance is built per ASPICE mode - see
`personas/reviewer_*.md` and `build_reviewers()` below - because a BA
reviewing Bidirectional Traceability looks for different things than one
reviewing Consistency or Verifiability (TASK-304's own modes); a single
generic persona covering all of them was judged too broad.

The model is asked for exactly one JSON object and nothing else, but no
`LLMClient` in `app.api.ports` exposes a JSON-mode/response-format switch, so
parsing here is defensive: a fenced ```json block is unwrapped, and every
missing field or invalid verdict raises `AgentError` naming the raw output,
rather than silently defaulting to a verdict the model never gave.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.api.ports import ChatMessage, LLMClient, LLMError

from .models import AgentError, ReviewResult, SourceRef
from .persona_loader import PERSONAS_DIR, Persona, load_persona

_VALID_VERDICTS: frozenset[str] = frozenset(("pass", "fail", "uncertain"))
REVIEWER_PERSONA_GLOB = "reviewer_*.md"
DEFAULT_REVIEW_MODE = "general"


def _format_sources(sources: list[SourceRef]) -> str:
    if not sources:
        return "(no sources were retrieved)"
    return "\n\n".join(f"[{s.label}] {s.source_filename} :: {s.heading_path}\n{s.text}" for s in sources)


def _user_message(question: str, sources: list[SourceRef], answer: str, expected_answer: str) -> str:
    parts = [
        f"Question:\n{question}",
        f"Retrieved sources:\n{_format_sources(sources)}",
        f"AI answer:\n{answer}",
    ]
    if expected_answer:
        parts.append(f"Reference answer (guidance only):\n{expected_answer}")
    return "\n\n".join(parts)


def _unwrap_code_fence(raw: str) -> str:
    text = raw.strip()
    if not text.startswith("```"):
        return text
    text = text.strip("`")
    first_line, _, rest = text.partition("\n")
    return rest.strip() if first_line.strip().lower() in ("json", "") else text.strip()


def _parse_verdict(raw: str, mode: str) -> ReviewResult:
    text = _unwrap_code_fence(raw)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AgentError(f"reviewer agent ({mode}) returned non-JSON output: {raw[:200]!r}") from exc
    if not isinstance(data, dict):
        raise AgentError(f"reviewer agent ({mode}) JSON is not an object: {raw[:200]!r}")

    missing = {"faithfulness", "relevance", "confidence", "reasoning"} - data.keys()
    if missing:
        raise AgentError(f"reviewer agent ({mode}) JSON missing field(s) {sorted(missing)}: {raw[:200]!r}")
    faithfulness, relevance = data["faithfulness"], data["relevance"]
    if faithfulness not in _VALID_VERDICTS or relevance not in _VALID_VERDICTS:
        raise AgentError(f"reviewer agent ({mode}) returned an unknown verdict: {raw[:200]!r}")
    try:
        confidence = float(data["confidence"])
    except (TypeError, ValueError) as exc:
        raise AgentError(f"reviewer agent ({mode}) confidence is not a number: {raw[:200]!r}") from exc

    return ReviewResult(
        mode=mode, faithfulness=faithfulness, relevance=relevance,
        confidence=max(0.0, min(1.0, confidence)), reasoning=str(data["reasoning"]).strip(),
    )


class ReviewerAgent:
    """Judges one (question, sources, answer) triple against the reviewer
    persona; raises `AgentError` rather than returning a fabricated verdict
    when the LLM call fails or its output cannot be parsed. `persona.name`
    becomes `ReviewResult.mode`, so one class serves every ASPICE mode -
    only the persona passed in differs."""

    def __init__(self, llm: LLMClient, *, persona: Persona | None = None, timeout: float = 60.0) -> None:
        self._llm = llm
        self._persona = persona or load_persona(PERSONAS_DIR / "reviewer_general.md")
        self._timeout = timeout

    @property
    def mode(self) -> str:
        return self._persona.name

    def review(
        self, question: str, sources: list[SourceRef], answer: str, expected_answer: str = "",
    ) -> ReviewResult:
        messages = [
            ChatMessage("system", self._persona.system_prompt),
            ChatMessage("user", _user_message(question, sources, answer, expected_answer)),
        ]
        try:
            raw = self._llm.complete(messages, timeout=self._timeout)
        except LLMError as exc:
            raise AgentError(f"reviewer agent ({self.mode}) LLM call failed: {exc}") from exc
        return _parse_verdict(raw, self.mode)


def build_reviewers(
    llm: LLMClient, *, personas_dir: Path = PERSONAS_DIR, timeout: float = 60.0,
) -> dict[str, ReviewerAgent]:
    """One `ReviewerAgent` per `reviewer_*.md` persona file, keyed by the
    persona's own `name` (its ASPICE mode). Adding a new specialist reviewer
    is then just a new persona file - no code change here or in
    `AgentManager`. Raises `AgentError` if no `general` persona is found: it
    is the fallback `AgentManager` uses for a mode with no dedicated
    reviewer, so at least one must exist.
    """
    reviewers = {
        persona.name: ReviewerAgent(llm, persona=persona, timeout=timeout)
        for persona in (load_persona(path) for path in sorted(personas_dir.glob(REVIEWER_PERSONA_GLOB)))
    }
    if DEFAULT_REVIEW_MODE not in reviewers:
        raise AgentError(f"no {DEFAULT_REVIEW_MODE!r} reviewer persona found in {personas_dir}")
    return reviewers
