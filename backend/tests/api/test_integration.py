"""Phase 3 end to end on the real components: upload, index, retrieve, prompt, answer.

Only the embedder (hash vectors) and the LLM are faked; the ingestion pipeline,
the Qdrant store (in memory), the hybrid retriever and the prompt registry are
the real TASK-201..304 code wired through `app.api.defaults`.
"""
from __future__ import annotations


from qdrant_client import QdrantClient

from app.api.defaults import DocumentIngestor, LazyRenderer, LazyRetriever, ReviewFinalizer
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
    # A shared client, not per-thread `:memory:` (QdrantStore.client's known
    # thread-local isolation bug): upload runs on one threadpool worker,
    # approve's embedding on another, so they must see the same collection.
    store = QdrantStore(64, client=QdrantClient(":memory:"))
    llm = RecordingLLM()
    client = make_client(
        ingestor=DocumentIngestor(),
        retriever=LazyRetriever(embedder, store),
        renderer=LazyRenderer(),
        llm=llm,
    )
    # Embedding now only happens once a document review is approved
    # (app.review.routes); inject the same fake embedder/store the test
    # inspects, instead of the process-wide singletons.
    client.app.state.review_finalizer = ReviewFinalizer(embedder, store)
    return client, store, llm


def _upload_and_approve(client, workspace_id="demo", process_id="SWE.1", filename="brake.md", data=MARKDOWN):
    up = client.post("/api/upload", data={"workspace_id": workspace_id, "process_id": process_id},
                     files={"file": (filename, data, "text/markdown")})
    assert up.status_code == 200, up.text
    body = up.json()
    assert body["status"] == "pending_review"
    approved = client.post(
        f"/api/document-reviews/{body['review_id']}/approve",
        json={"workspace_id": workspace_id, "reviewer": "qa-lead"},
    )
    assert approved.status_code == 200, approved.text
    return up, approved


def test_upload_indexes_and_query_answers_with_cited_sources(make_client):
    client, store, llm = _client(make_client)

    up, approved = _upload_and_approve(client)
    assert store.count("demo") == up.json()["chunk_count"] > 0
    assert approved.json()["status"] == "approved"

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


def test_query_before_approval_finds_no_evidence(make_client):
    client, store, _ = _client(make_client)
    up = client.post("/api/upload", data={"workspace_id": "demo", "process_id": "SWE.1"},
                     files={"file": ("brake.md", MARKDOWN, "text/markdown")})
    assert up.status_code == 200 and up.json()["status"] == "pending_review"
    assert store.count("demo") == 0  # nothing embedded until the review is approved

    r = client.post("/api/query", json={"workspace_id": "demo", "question": "How fast is release?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "The workspace has no relevant information for this question."
    assert body["sources"] == [] and body["grounded"] is False and body["evidence_count"] == 0


def test_rejected_review_is_never_embedded(make_client):
    client, store, _ = _client(make_client)
    up = client.post("/api/upload", data={"workspace_id": "demo", "process_id": "SWE.1"},
                     files={"file": ("brake.md", MARKDOWN, "text/markdown")})
    review_id = up.json()["review_id"]
    r = client.post(f"/api/document-reviews/{review_id}/reject",
                    json={"workspace_id": "demo", "reviewer": "qa-lead", "note": "wrong document"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert store.count("demo") == 0
    assert client.get("/api/files", params={"workspace_id": "demo"}).json()[0]["status"] == "rejected"


def test_reupload_does_not_duplicate_points(make_client):
    client, store, _ = _client(make_client)
    _upload_and_approve(client)
    # Same filename again: routes_files' duplicate check short-circuits
    # before parsing, so no second review is even created.
    again = client.post("/api/upload", data={"workspace_id": "demo", "process_id": "SWE.1"},
                        files={"file": ("brake.md", MARKDOWN, "text/markdown")})
    assert again.status_code == 200 and again.json()["format"] == "skipped"
    assert store.count("demo") == len(list(store.iter_chunks("demo"))) > 0
    _, approved = _upload_and_approve(client, workspace_id="solo")
    per_upload = approved.json()["counts_by_type"]
    assert store.count("demo") == sum(per_upload.values())  # two uploads of one file hold one copy of its chunks
