"""Condenses a closed session's Q&A turns into the two chunk kinds this
project is allowed to keep: a summary of the main points, and references
to the AUTOSAR material behind them (TASK-408). Never the material's own
text, and never an image or code snippet - every chunk is built from text
already passed through `sanitize.strip_images_and_code`.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from .models import SessionChunk, SessionContextError
from .sanitize import strip_images_and_code

_AUTOSAR_URL_RE = re.compile(r"https?://(?:www\.)?autosar\.org\S*", re.IGNORECASE)
MAX_SUMMARY_CHARS = 2000
MAX_POINTS = 12


@dataclass(frozen=True)
class SessionSource:
    """One piece of evidence a session turn cited - a local document or an
    AUTOSAR web resource. Deliberately smaller than `app.api.schemas.Source`
    or `app.agents.models.SourceRef`: this storage-only package never
    imports the live API/agents types, the same reasoning `SourceRef`
    itself already applies one layer up."""

    source_filename: str = ""
    heading_path: str = ""
    url: str = ""


@dataclass(frozen=True)
class SessionTurn:
    """One question/answer exchange from the session transcript."""

    question: str
    answer: str
    sources: tuple[SessionSource, ...] = field(default_factory=tuple)


def _point(turn: SessionTurn) -> str:
    question = strip_images_and_code(turn.question)
    answer = strip_images_and_code(turn.answer)
    if question and answer:
        return f"Q: {question}\nA: {answer}"
    return question or answer


def build_summary_chunk(turns: Sequence[SessionTurn]) -> SessionChunk:
    """One condensed chunk: the main point of every turn, oldest first,
    capped so the stored record stays short and unambiguous rather than a
    transcript dump."""
    if not turns:
        raise SessionContextError("cannot summarise a session with no turns")
    points = [p for p in (_point(t) for t in turns) if p][:MAX_POINTS]
    if not points:
        raise SessionContextError("no summarisable content in the given turns")
    text = "\n\n".join(points)
    if len(text) > MAX_SUMMARY_CHARS:
        text = text[: MAX_SUMMARY_CHARS - 1].rstrip() + "…"
    return SessionChunk("summary", text)


def _local_citation(source: SessionSource) -> str:
    name = source.source_filename.strip()
    if not name:
        return ""
    heading = source.heading_path.strip()
    return f"{name} > {heading}" if heading else name


def extract_reference_chunks(turns: Sequence[SessionTurn]) -> list[SessionChunk]:
    """One chunk per distinct AUTOSAR reference mentioned across the
    session - a website URL or a local document citation - in first-seen
    order, never the cited text itself."""
    seen: set[str] = set()
    refs: list[str] = []

    def _add(ref: str) -> None:
        if ref and ref not in seen:
            seen.add(ref)
            refs.append(ref)

    for turn in turns:
        for match in _AUTOSAR_URL_RE.finditer(f"{turn.question}\n{turn.answer}"):
            _add(match.group(0))
        for source in turn.sources:
            _add(source.url.strip())
            _add(_local_citation(source))

    return [SessionChunk("reference", strip_images_and_code(ref)) for ref in refs]


def build_session_chunks(turns: Sequence[SessionTurn]) -> list[SessionChunk]:
    """The summary chunk followed by every distinct reference chunk - the
    full condensed context for one session, ready for
    `storage.save_session`."""
    return [build_summary_chunk(turns), *extract_reference_chunks(turns)]
