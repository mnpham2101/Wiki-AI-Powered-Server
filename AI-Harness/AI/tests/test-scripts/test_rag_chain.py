import logging
from langchain_core.language_models.fake_chat_models import FakeListChatModel
import ai_service.rag.chain as chain
from ai_service.llm.fakes import make_echo_chat_model
from ai_service.rag.prompt import NOT_FOUND
from ai_service.retrieval import RetrievedChunk

V1 = RetrievedChunk("Every Falcon X2 drone must receive a routine inspection every 30 days.",
                    {"owner_type": "user", "owner_id": "alice", "doc_id": "d1", "version": 1,
                     "source": "falcon-maintenance-policy.md", "chunk_index": 2, "chunk_id": "d1:v1:2"}, 0.81)

def _patch(monkeypatch, chunks, calls=None):
    def fake_retrieve(user_id, query, strategy="dense", k=4, *, where=None, client=None, embedding_function=None):
        if calls is not None:
            calls.append((user_id, query, strategy, k, client, embedding_function))
        return chunks
    monkeypatch.setattr(chain, "retrieve", fake_retrieve)

def test_echo_answer_contains_retrieved_v1_fact(monkeypatch):
    _patch(monkeypatch, [V1])
    out = chain.answer_question("alice", "How often is inspection?", llm=make_echo_chat_model())
    assert out["answer"].startswith("ECHO:") and "every 30 days" in out["answer"]
    assert out["sources"][0]["label"] == "D1" and out["sources"][0]["version"] == 1

def test_retrieve_scoped_to_caller_and_gets_deps(monkeypatch):
    calls = []
    _patch(monkeypatch, [V1], calls)
    chain.answer_question("alice", "Q?", strategy="sparse", k=3, llm=make_echo_chat_model(),
                          client="CLIENT", embedding_function="EF")
    assert calls == [("alice", "Q?", "sparse", 3, "CLIENT", "EF")]

def test_no_context_returns_not_found_without_calling_llm(monkeypatch):
    _patch(monkeypatch, [])
    out = chain.answer_question("bob", "Q?", llm=FakeListChatModel(responses=[]))  # would fail if called
    assert out == {"answer": NOT_FOUND, "sources": []}

def test_scripted_llm_text_is_returned(monkeypatch):
    _patch(monkeypatch, [V1])
    out = chain.answer_question("alice", "Q?", llm=FakeListChatModel(responses=["Every 30 days [D1]."]))
    assert out["answer"] == "Every 30 days [D1]."

def test_logs_query_context_answer_in_order(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="ai.rag")
    _patch(monkeypatch, [V1])
    chain.answer_question("alice", "Q?", llm=make_echo_chat_model())
    msgs = [r.getMessage() for r in caplog.records if r.name == "ai.rag"]
    assert [m.split()[0] for m in msgs] == ["event=rag.query", "event=rag.context", "event=rag.answer"]
    assert "labels=D1=d1:v1:2" in msgs[1]
