"""Phase 3 end to end on the real components: upload, index, retrieve, prompt, answer.

Only the embedder (hash vectors) and the LLM are faked; the ingestion pipeline,
the Qdrant store (in memory), the hybrid retriever and the prompt registry are
the real TASK-201..304 code wired through `app.api.defaults`.
"""
from __future__ import annotations


from app.api.defaults import IndexingIngestor, LazyRenderer, LazyRetriever
from app.vectorstore import FakeEmbedder, QdrantStore

from .fakes import MARKDOWN, FakeLLM


class RecordingLLM(FakeLLM):
    def __init__(self):
        super().__init__()
        self.messages = None

    def complete(self, messages, *, timeout):
        self.messages = list(messages)
        return super().complete(messages, timeout=timeout)


def _client(make_client):
    embedder = FakeEmbedder(dim=64)
    store = QdrantStore(64, ":memory:")
    llm = RecordingLLM()
    client = make_client(
        ingestor=IndexingIngestor(embedder, store),
        retriever=LazyRetriever(embedder, store),
        renderer=LazyRenderer(),
        llm=llm,
    )
    return client, store, llm


def test_upload_indexes_and_query_answers_with_cited_sources(make_client):
    client, store, llm = _client(make_client)

    up = client.post("/api/upload", data={"workspace_id": "demo", "process_id": "SWE.1"},
                     files={"file": ("brake.md", MARKDOWN, "text/markdown")})
    assert up.status_code == 200, up.text
    assert store.count("demo") == up.json()["chunk_count"] > 0

    r = client.post("/api/query", json={"workspace_id": "demo", "mode": "traceability", "k": 3,
                                        "question": "How fast must the brake controller release pressure?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["answer"] and body["sources"]
    assert any("50 ms" in s["text"] for s in body["sources"])
    assert all(s["source_filename"] == "brake.md" for s in body["sources"])
    # the real registry built a grounded prompt: system rules plus numbered context
    assert [m.role for m in llm.messages][:1] == ["system"]
    assert "[1]" in "\n".join(m.content for m in llm.messages)

    assert client.post("/api/query", json={"workspace_id": "other", "question": "q"}).status_code == 404


def test_reupload_does_not_duplicate_points(make_client):
    client, store, _ = _client(make_client)
    for _ in range(2):
        client.post("/api/upload", data={"workspace_id": "demo", "process_id": "SWE.1"},
                    files={"file": ("brake.md", MARKDOWN, "text/markdown")})
    assert store.count("demo") == len(list(store.iter_chunks("demo"))) > 0
    per_upload = client.post("/api/upload", data={"workspace_id": "solo", "process_id": "SWE.1"},
                             files={"file": ("brake.md", MARKDOWN, "text/markdown")}).json()["chunk_count"]
    assert store.count("demo") == per_upload  # two uploads of one file hold one copy of its chunks
