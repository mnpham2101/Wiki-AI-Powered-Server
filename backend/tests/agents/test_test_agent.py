from __future__ import annotations

import pytest

from app.agents.models import AgentError
from app.agents.test_agent import NO_EVIDENCE_ANSWER, TestAgent
from app.api.ports import ChatMessage, LLMError, RetrievedChunk
from app.chunking import Chunk


def _chunk(i: int, **kw) -> Chunk:
    fields = dict(chunk_type="text", text=f"Evidence {i}.", heading_path=["Spec", f"{i} Section"],
                  doc_id="doc1", source_filename="spec.md")
    return Chunk(**{**fields, **kw})


class _Retriever:
    def __init__(self, chunks=()):
        self.chunks = list(chunks)
        self.calls: list[tuple] = []

    def retrieve(self, workspace_id, query, k=5, filters=None):
        self.calls.append((workspace_id, query, k, filters))
        return [RetrievedChunk(c, score=1.0 - 0.1 * i) for i, c in enumerate(self.chunks)]


class _Renderer:
    def __init__(self):
        self.calls: list[dict] = []

    def render(self, name, *, question, contexts, process_id=None, version=None):
        self.calls.append(dict(name=name, question=question, contexts=list(contexts), process_id=process_id))
        return [ChatMessage("system", f"mode={name}"), ChatMessage("user", question)]


class _LLM:
    def __init__(self, answer="An answer.", error: Exception | None = None):
        self.answer, self.error = answer, error
        self.calls: list[tuple] = []

    def complete(self, messages, *, timeout):
        self.calls.append((list(messages), timeout))
        if self.error:
            raise self.error
        return self.answer


def test_run_returns_answer_and_sources():
    retriever = _Retriever([_chunk(1), _chunk(2, chunk_type="table", doc_id="doc2", source_filename="req.docx")])
    agent = TestAgent(retriever, _Renderer(), _LLM("The answer [1] [2]."))
    answer, sources = agent.run("ws", "What limits?")
    assert answer == "The answer [1] [2]."
    assert [s.label for s in sources] == [1, 2]
    assert sources[1].chunk_type == "table" and sources[1].source_filename == "req.docx"


def test_run_returns_no_evidence_answer_without_calling_the_llm():
    llm = _LLM()
    answer, sources = TestAgent(_Retriever([]), _Renderer(), llm).run("ws", "q")
    assert answer == NO_EVIDENCE_ANSWER
    assert sources == []
    assert llm.calls == []


def test_run_passes_process_id_mode_and_k_through():
    retriever = _Retriever([_chunk(1)])
    renderer = _Renderer()
    TestAgent(retriever, renderer, _LLM()).run("ws", "q", process_id="SWE.1", mode="traceability", k=3)
    assert retriever.calls == [("ws", "q", 3, {"process_id": "SWE.1"})]
    assert renderer.calls[0]["name"] == "traceability" and renderer.calls[0]["process_id"] == "SWE.1"


def test_run_defaults_k_and_omits_filters_without_a_process_id():
    retriever = _Retriever([_chunk(1)])
    TestAgent(retriever, _Renderer(), _LLM(), default_k=5).run("ws", "q")
    assert retriever.calls == [("ws", "q", 5, None)]


def test_run_wraps_llm_failure_as_agent_error():
    agent = TestAgent(_Retriever([_chunk(1)]), _Renderer(), _LLM(error=LLMError("boom")))
    with pytest.raises(AgentError, match="could not get an answer"):
        agent.run("ws", "q")


def test_run_wraps_retriever_failure_as_agent_error():
    # A down embedder or vector store raises whatever error type the
    # retriever's own dependencies use (Retriever declares none); this must
    # become a clean AgentError, not crash the route as an unhandled 500 -
    # reproduces a real failure seen live: the embedding call inside
    # retrieval failed with a plain RuntimeError from the provider.
    class _FailingRetriever:
        def retrieve(self, workspace_id, query, k=5, filters=None):
            raise RuntimeError("embedding request failed: 403 key_model_access_denied")

    agent = TestAgent(_FailingRetriever(), _Renderer(), _LLM())
    with pytest.raises(AgentError, match="could not retrieve context"):
        agent.run("ws", "q")
