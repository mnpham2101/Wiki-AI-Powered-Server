from .fakes import FakeLLM, FakeRenderer, FakeRetriever, make_chunk


def _rig(make_client, seed_workspace):
    chunks = [make_chunk(1), make_chunk(2, chunk_type="table", doc_id="doc2", source_filename="req.docx")]
    ports = dict(retriever=FakeRetriever(chunks), renderer=FakeRenderer(), llm=FakeLLM())
    seed_workspace("demo")
    return make_client(**ports), ports


def test_streaming_query_returns_sse_chunks(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace)
    with client.stream("POST", "/api/query/stream", json={"workspace_id": "demo", "question": "What limits?"}) as response:
        payload = b"".join(response.iter_bytes())

    assert response.status_code == 200
    text = payload.decode("utf-8", errors="replace")
    assert "event: delta" in text or "data:" in text
    assert "Answer" in text


def test_mcp_tools_list_and_call(make_client, seed_workspace):
    client, _ = _rig(make_client, seed_workspace)

    list_resp = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    assert list_resp.status_code == 200, list_resp.text
    tools = list_resp.json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert {"workspace_search", "health_check"}.issubset(names)

    call_resp = client.post("/api/mcp", json={
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "workspace_search", "arguments": {"workspace_id": "demo", "question": "What limits?"}},
    })
    assert call_resp.status_code == 200, call_resp.text
    body = call_resp.json()
    assert body["result"]["content"][0]["text"]
