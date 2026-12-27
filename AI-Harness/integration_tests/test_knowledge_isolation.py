from harness import CORE_GLOSSARY_PATH, QUESTIONS, USECASE, V1_PATH

CORE_Q = USECASE["core_questions"][0]
MUST_NOT_SEE = USECASE["isolation"]["other_user_must_not_see"]


def _accept_glossary(h) -> str:
    doc_id = h.upload("alice", CORE_GLOSSARY_PATH, name=CORE_GLOSSARY_PATH.name)["doc_id"]
    h.request_review("alice", doc_id)
    assert h.accept("carol", doc_id)["status"] == "accepted"
    return doc_id


def test_accepted_document_is_embedded_in_core_kb(harness):
    doc_id = _accept_glossary(harness)
    items = harness.items("core_kb", doc_id)
    assert items["ids"] and all(i.startswith(f"{doc_id}:v1:") for i in items["ids"])
    assert {m["owner_type"] for m in items["metadatas"]} == {"core"}
    assert any(CORE_Q["expected"][0] in d for d in items["documents"])


def test_second_user_retrieves_accepted_document_from_core(harness):
    doc_id = _accept_glossary(harness)
    for user in ("bob", "alice"):
        res = harness.ask(user, CORE_Q["question"])
        assert CORE_Q["expected"][0] in res["answer"], user
        assert any(s["label"].startswith("K") and s["doc_id"] == doc_id for s in res["sources"]), user


def test_bob_never_retrieves_alice_private_document(harness):
    _accept_glossary(harness)
    doc_id = harness.upload("alice", V1_PATH)["doc_id"]
    harness.approve("alice", doc_id)
    for q in QUESTIONS:
        res = harness.ask("bob", q["question"])
        assert all(s["doc_id"] != doc_id for s in res["sources"]), q["id"]
        assert not any(f in res["answer"] for f in MUST_NOT_SEE), q["id"]


def test_body_user_id_is_ignored(harness):
    doc_id = harness.upload("alice", V1_PATH)["doc_id"]
    harness.approve("alice", doc_id)
    r = harness.backend.post("/api/ask", json={"question": QUESTIONS[0]["question"], "user_id": "alice"}, headers={"X-User-Id": "bob"})
    assert r.status_code == 200 and "every 30 days" not in r.json()["answer"]


def test_no_context_says_i_dont_know(harness):
    assert harness.ask("bob", QUESTIONS[0]["question"])["answer"] == "I don't know based on the provided documents."
