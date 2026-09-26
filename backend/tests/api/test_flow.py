"""Upload then query on fakes: sources match what the ingest produced."""
from app.api.ports import RetrievedChunk

from .fakes import MARKDOWN, FakeIngestor, FakeLLM, FakeRenderer


class StoreRetriever:
    """Returns the chunks the ingestor 'stored', best first."""

    def __init__(self, store):
        self.store = store

    def retrieve(self, workspace_id, query, k=5, filters=None):
        chunks = self.store.get(workspace_id, [])[:k]
        return [RetrievedChunk(c, score=1.0 - 0.1 * i, sources=("vector",)) for i, c in enumerate(chunks)]


def test_upload_then_query_flow(make_client):
    ingestor, renderer = FakeIngestor(), FakeRenderer()
    client = make_client(ingestor=ingestor, retriever=StoreRetriever(ingestor.store), renderer=renderer, llm=FakeLLM())

    empty = client.post("/api/query", json={"workspace_id": "demo", "question": "limits?"})
    assert empty.status_code == 404  # nothing uploaded yet

    up = client.post("/api/upload", data={"workspace_id": "demo", "process_id": "SWE.1"},
                     files={"file": ("brake.md", MARKDOWN, "text/markdown")})
    assert up.status_code == 200

    r = client.post("/api/query", json={"workspace_id": "demo", "question": "How fast is release?", "k": 20})
    assert r.status_code == 200
    body = r.json()
    stored = ingestor.store["demo"]
    assert len(body["sources"]) == len(stored) == up.json()["chunk_count"]
    for source, chunk in zip(body["sources"], stored):
        assert source["text"] == chunk.text and source["doc_id"] == chunk.doc_id
        assert source["source_filename"] == "brake.md"
        assert source["heading_path"] == " > ".join(chunk.heading_path)
    assert [s["label"] for s in body["sources"]] == list(range(1, len(stored) + 1))
    assert any("50 ms" in s["text"] for s in body["sources"])
    assert [c.label for c in renderer.calls[0]["contexts"]] == [s["label"] for s in body["sources"]]

    other = client.post("/api/query", json={"workspace_id": "other", "question": "q"})
    assert other.status_code == 404  # workspaces are isolated
