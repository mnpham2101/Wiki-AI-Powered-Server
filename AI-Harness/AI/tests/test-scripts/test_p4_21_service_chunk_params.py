import pytest
from conftest import FakeBackendClient

from ai_service.vectorstore.service import EmbeddingService, default_chunk


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, documents, strategy, **params):
        self.calls.append(params)
        return default_chunk(documents, strategy, **params)


@pytest.fixture
def backend(asset_bytes):
    return FakeBackendClient({"D1": asset_bytes("alice/greenhouse-policy-v1.md")})


def embed(chroma_client, fake_ef, backend, rec=None, **kw):
    svc = EmbeddingService(chroma_client, fake_ef, backend, chunk_fn=rec or Recorder())
    return svc, svc.embed_document("user", "alice", "D1", kw.pop("version", 1), "greenhouse-policy.md", **kw)


def test_no_params_forwards_nothing(chroma_client, fake_ef, backend):
    rec = Recorder()
    _, r = embed(chroma_client, fake_ef, backend, rec)
    assert rec.calls == [{}]
    plain = EmbeddingService(chroma_client, fake_ef, backend)
    assert plain.embed_document("user", "alice", "D1", 1, "greenhouse-policy.md")["chunk_count"] == r["chunk_count"]


def test_plain_two_arg_chunk_fn_still_works(chroma_client, fake_ef, backend):
    svc = EmbeddingService(chroma_client, fake_ef, backend, chunk_fn=lambda d, s: default_chunk(d, s))
    assert svc.embed_document("user", "alice", "D1", 1, "greenhouse-policy.md")["chunk_count"] >= 1


def test_size_and_overlap_forwarded_and_change_chunk_count(chroma_client, fake_ef, backend, tmp_path):
    base = embed(chroma_client, fake_ef, backend)[1]["chunk_count"]
    rec = Recorder()
    from ai_service.vectorstore.client import connect
    _, r = embed(connect(tmp_path / "other"), fake_ef, backend, rec, chunk_size=200, chunk_overlap=0)
    print("default chunks:", base, "| size=200 chunks:", r["chunk_count"])
    assert rec.calls == [{"chunk_size": 200, "chunk_overlap": 0}]
    assert r["chunk_count"] > base


def test_none_values_are_dropped(chroma_client, fake_ef, backend):
    rec = Recorder()
    embed(chroma_client, fake_ef, backend, rec, chunk_size=200)
    assert rec.calls == [{"chunk_size": 200}]


def test_log_reports_params(chroma_client, fake_ef, backend, caplog):
    caplog.set_level("INFO")
    embed(chroma_client, fake_ef, backend, chunk_size=200)
    msgs = [r.getMessage() for r in caplog.records if "event=embedding.chunked" in r.getMessage()]
    assert "chunk_size=200 chunk_overlap=default" in msgs[0]
    caplog.clear()
    embed(chroma_client, fake_ef, backend)
    msgs = [r.getMessage() for r in caplog.records if "event=embedding.chunked" in r.getMessage()]
    assert "chunk_size=default chunk_overlap=default" in msgs[0]


def test_invalid_combination_raises_and_keeps_previous_version(chroma_client, fake_ef, backend, asset_bytes):
    svc, _ = embed(chroma_client, fake_ef, backend)
    backend.files["D1"] = asset_bytes("alice/greenhouse-policy-v2.md")
    with pytest.raises(ValueError):
        svc.embed_document("user", "alice", "D1", 2, "greenhouse-policy.md", chunk_size=10, chunk_overlap=50)
    items = svc.collection_items("user_alice", "D1")
    assert {m["version"] for m in items["metadatas"]} == {1}
