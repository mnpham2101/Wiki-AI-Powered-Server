from .fakes import FakeLLM, FakeRenderer, FakeRetriever, make_chunk


def _rig(make_client, seed_workspace, chunks=None, llm=None, ws="demo"):
    chunks = [make_chunk(1), make_chunk(2, chunk_type="table", doc_id="doc2", source_filename="req.docx")] if chunks is None else chunks
    ports = dict(retriever=FakeRetriever(chunks), renderer=FakeRenderer(), llm=llm or FakeLLM())
    if ws:
        seed_workspace(ws)
    return make_client(**ports), ports


def test_query_happy_path_sources_schema(make_client, seed_workspace):
    client, p = _rig(make_client, seed_workspace)
    r = client.post("/api/query", json={"workspace_id": "demo", "question": "What limits?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["answer"] == "Answer [1] [2]."
    assert body["sources"] == [
        {"label": 1, "doc_id": "doc1", "source_filename": "spec.md", "heading_path": "Spec > 1 Section",
         "chunk_type": "text", "score": 1.0, "text": "Evidence 1."},
        {"label": 2, "doc_id": "doc2", "source_filename": "req.docx", "heading_path": "Spec > 2 Section",
         "chunk_type": "table", "score": 0.9, "text": "Evidence 2."},
    ]


def test_k_process_and_mode_reach_the_ports(make_client, seed_workspace):
    client, p = _rig(make_client, seed_workspace)
    client.post("/api/query", json={"workspace_id": "demo", "question": "q", "k": 3, "process_id": "SWE.1",
                                     "mode": "traceability"})
    assert p["retriever"].calls == [("demo", "q", 3, {"process_id": "SWE.1"})]
    (call,) = p["renderer"].calls
    assert (call["name"], call["process_id"], call["question"]) == ("traceability", "SWE.1", "q")


def test_defaults_when_optional_fields_omitted(make_client, seed_workspace):
    client, p = _rig(make_client, seed_workspace)
    client.post("/api/query", json={"workspace_id": "demo", "question": "q"})
    assert p["retriever"].calls == [("demo", "q", 5, None)]
    assert p["renderer"].calls[0]["name"] == "general" and p["renderer"].calls[0]["process_id"] is None
    assert p["llm"].calls[0][1] == 60.0  # timeout from settings


def test_labels_in_prompt_equal_labels_in_sources(make_client, seed_workspace):
    client, p = _rig(make_client, seed_workspace)
    body = client.post("/api/query", json={"workspace_id": "demo", "question": "q"}).json()
    contexts = p["renderer"].calls[0]["contexts"]
    assert [c.label for c in contexts] == [s["label"] for s in body["sources"]] == [1, 2]
    assert contexts[0].source == "spec.md" and contexts[0].location == "Spec > 1 Section"
    assert contexts[1].chunk_type == "table" and contexts[1].text == "Evidence 2."
    messages, _ = p["llm"].calls[0]
    assert [m.role for m in messages] == ["system", "user"]


def test_no_evidence_skips_the_llm(make_client, seed_workspace):
    client, p = _rig(make_client, seed_workspace, chunks=[])
    r = client.post("/api/query", json={"workspace_id": "demo", "question": "q"})
    assert r.status_code == 200 and r.json()["sources"] == [] and r.json()["answer"]
    assert p["llm"].calls == [] and p["renderer"].calls == []


def test_citation_validation_flags_missing_or_invalid_labels(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace, llm=FakeLLM(answer="Grounded answer without a citation."))
    missing = client.post("/api/query", json={"workspace_id": "demo", "question": "q"})
    assert missing.status_code == 200
    body = missing.json()
    assert body["grounded"] is False
    assert body["citation_valid"] is False
    assert any("missing" in issue.lower() for issue in body["citation_issues"])

    client, _ = _rig(make_client, seed_workspace, llm=FakeLLM(answer="Grounded answer [99]."))
    invalid = client.post("/api/query", json={"workspace_id": "demo", "question": "q"})
    assert invalid.status_code == 200
    body = invalid.json()
    assert body["grounded"] is False
    assert body["citation_valid"] is False
    assert any("99" in issue for issue in body["citation_issues"])


def test_blocking_ports_run_off_the_event_loop(make_client, seed_workspace):
    client, p = _rig(make_client, seed_workspace)
    client.post("/api/query", json={"workspace_id": "demo", "question": "q"})
    assert p["retriever"].loop_flags == [False] and p["llm"].loop_flags == [False]
