import pytest
from harness import QUESTIONS, V1_PATH, V2_PATH

pytestmark = pytest.mark.live

def _has_any(text: str, words: list[str]) -> bool:
    return any(w.lower() in text.lower() for w in words)

def test_live_uc1_then_uc2(live_harness):
    h = live_harness
    doc_id = h.upload("alice", V1_PATH)["doc_id"]
    h.approve("alice", doc_id)
    for q in QUESTIONS:
        a = h.ask("alice", q["question"])["answer"]
        print(f"[live UC-1] {q['id']}: {a}")
        assert _has_any(a, q["live_v1_include"]), (q["id"], a)

    h.replace("alice", doc_id, V2_PATH)
    h.approve("alice", doc_id)
    for q in QUESTIONS:
        a = h.ask("alice", q["question"])["answer"]
        print(f"[live UC-2] {q['id']}: {a}")
        assert _has_any(a, q["live_v2_include"]), (q["id"], a)
        assert not _has_any(a, q["live_v2_exclude"]), (q["id"], a)

def test_live_out_of_context_question_says_dont_know(live_harness):
    h = live_harness
    doc_id = h.upload("alice", V1_PATH)["doc_id"]
    h.approve("alice", doc_id)
    a = h.ask("alice", "What colour is the Falcon X2 carrying case?")["answer"]
    assert "don't know" in a.lower(), a
