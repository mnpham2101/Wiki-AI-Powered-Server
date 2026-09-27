from __future__ import annotations

import pytest

from app.agents.models import AgentError, SourceRef
from app.agents.persona_loader import Persona
from app.agents.reviewer_agent import ReviewerAgent
from app.api.ports import LLMError

PERSONA = Persona(name="reviewer_agent", model="GPT-4o-mini", system_prompt="You are a reviewer.")
SOURCES = [SourceRef(label=1, source_filename="spec.md", heading_path="Spec > 1", chunk_type="text", text="Evidence.")]


class _StubLLM:
    def __init__(self, answer: str | None = None, error: Exception | None = None):
        self.answer, self.error = answer, error
        self.calls: list[tuple] = []

    def complete(self, messages, *, timeout):
        self.calls.append((list(messages), timeout))
        if self.error:
            raise self.error
        return self.answer


def test_review_parses_a_clean_json_verdict():
    llm = _StubLLM('{"faithfulness":"pass","relevance":"pass","confidence":0.9,"reasoning":"Grounded and on-topic."}')
    result = ReviewerAgent(llm, persona=PERSONA).review("What is X?", SOURCES, "X is Y.")
    assert result.faithfulness == "pass" and result.relevance == "pass"
    assert result.confidence == 0.9
    assert "Grounded" in result.reasoning


def test_review_unwraps_a_markdown_code_fence():
    llm = _StubLLM('```json\n{"faithfulness":"fail","relevance":"pass","confidence":0.4,"reasoning":"Not grounded."}\n```')
    result = ReviewerAgent(llm, persona=PERSONA).review("q", SOURCES, "a")
    assert result.faithfulness == "fail" and result.confidence == 0.4


def test_review_clamps_out_of_range_confidence():
    llm = _StubLLM('{"faithfulness":"pass","relevance":"pass","confidence":1.7,"reasoning":"..."}')
    result = ReviewerAgent(llm, persona=PERSONA).review("q", SOURCES, "a")
    assert result.confidence == 1.0


def test_review_raises_on_non_json_output():
    llm = _StubLLM("Sure, I think this looks fine!")
    with pytest.raises(AgentError, match="non-JSON"):
        ReviewerAgent(llm, persona=PERSONA).review("q", SOURCES, "a")


def test_review_raises_on_missing_field():
    llm = _StubLLM('{"faithfulness":"pass","relevance":"pass","confidence":0.5}')
    with pytest.raises(AgentError, match="missing field"):
        ReviewerAgent(llm, persona=PERSONA).review("q", SOURCES, "a")


def test_review_raises_on_unknown_verdict():
    llm = _StubLLM('{"faithfulness":"maybe","relevance":"pass","confidence":0.5,"reasoning":"x"}')
    with pytest.raises(AgentError, match="unknown verdict"):
        ReviewerAgent(llm, persona=PERSONA).review("q", SOURCES, "a")


def test_review_raises_on_non_numeric_confidence():
    llm = _StubLLM('{"faithfulness":"pass","relevance":"pass","confidence":"high","reasoning":"x"}')
    with pytest.raises(AgentError, match="not a number"):
        ReviewerAgent(llm, persona=PERSONA).review("q", SOURCES, "a")


def test_review_wraps_llm_failure_as_agent_error():
    llm = _StubLLM(error=LLMError("boom"))
    with pytest.raises(AgentError, match="LLM call failed"):
        ReviewerAgent(llm, persona=PERSONA).review("q", SOURCES, "a")


def test_review_sends_persona_as_system_message_and_includes_sources_and_reference():
    llm = _StubLLM('{"faithfulness":"pass","relevance":"pass","confidence":1.0,"reasoning":"ok"}')
    ReviewerAgent(llm, persona=PERSONA).review("What is X?", SOURCES, "X is Y.", expected_answer="Reference answer.")
    messages, timeout = llm.calls[0]
    assert messages[0].role == "system" and messages[0].content == PERSONA.system_prompt
    assert "Evidence." in messages[1].content
    assert "Reference answer." in messages[1].content
    assert timeout == 60.0


def test_review_reports_no_sources_explicitly():
    llm = _StubLLM('{"faithfulness":"fail","relevance":"fail","confidence":0.0,"reasoning":"no evidence"}')
    ReviewerAgent(llm, persona=PERSONA).review("q", [], "a")
    messages, _ = llm.calls[0]
    assert "no sources were retrieved" in messages[1].content
