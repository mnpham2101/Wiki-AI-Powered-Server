from ai_service.rag.prompt import NOT_FOUND, RAG_PROMPT, format_context
from ai_service.retrieval import RetrievedChunk

def _chunk(text, owner_type="user", doc_id="d1", version=1, idx=0):
    return RetrievedChunk(text, {"owner_type": owner_type, "owner_id": "alice" if owner_type == "user" else "",
                                 "doc_id": doc_id, "version": version, "source": "falcon-maintenance-policy.md",
                                 "chunk_index": idx, "chunk_id": f"{doc_id}:v{version}:{idx}",
                                 "section": "## Routine inspection interval"}, 0.8)

def test_labels_user_chunks_D_and_core_chunks_K():
    ctx, sources = format_context([_chunk("every 30 days"), _chunk("Quiet Hold", "core", "g1"), _chunk("Team Kestrel", idx=1)])
    assert [s["label"] for s in sources] == ["D1", "K1", "D2"]
    assert ctx.startswith("[D1] source=falcon-maintenance-policy.md version=1")
    assert "[K1]" in ctx and "every 30 days" in ctx

def test_sources_follow_contract_shape():
    _, sources = format_context([_chunk("x", version=2, idx=3)])
    assert sources == [{"label": "D1", "doc_id": "d1", "version": 2, "source": "falcon-maintenance-policy.md", "chunk_index": 3}]

def test_empty_chunks_give_empty_context():
    assert format_context([]) == ("", [])

def test_rules_first_and_reminder_last():
    msgs = RAG_PROMPT.format_messages(context="[D1] x", question="Q?")
    assert msgs[0].type == "system" and "ONLY" in msgs[0].content
    assert msgs[-1].type == "human" and msgs[-1].content.endswith(NOT_FOUND)
    assert "Question: Q?" in msgs[-1].content
