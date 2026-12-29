import re
from pathlib import Path

import pytest
from conftest import FakeBackendClient

from ai_service.backend_client import BackendError
from ai_service.vectorstore.service import EmbeddingService

# backend.file_fetched is logged by the real BackendClient only; FakeBackendClient does not emit it.
EVENTS = ["embedding.started", "embedding.chunked",
          "embedding.deleted", "embedding.added", "embedding.verified"]


def events(caplog):
    return [m.group(1) for r in caplog.records if (m := re.search(r"event=(\S+)", r.getMessage()))]


@pytest.fixture
def backend(asset_bytes):
    return FakeBackendClient({"D1": asset_bytes("alice/greenhouse-policy-v1.md")})


def test_uc1_then_uc2(chroma_client, fake_ef, backend, asset_bytes, caplog):
    caplog.set_level("INFO")
    svc = EmbeddingService(chroma_client, fake_ef, backend)

    r1 = svc.embed_document("user", "alice", "D1", 1, "greenhouse-policy.md")
    items = svc.collection_items("user_alice", "D1")
    print("UC-1:", r1, "| versions:", {m["version"] for m in items["metadatas"]})
    assert r1["collection"] == "user_alice" and r1["chunk_count"] >= 1
    assert r1["chunk_count"] == len(items["ids"])
    assert {m["version"] for m in items["metadatas"]} == {1}
    assert any("06:30" in d for d in items["documents"])
    assert items["metadatas"][0]["source"] == "greenhouse-policy.md"
    assert backend.calls == [("D1", "alice")]

    backend.files["D1"] = asset_bytes("alice/greenhouse-policy-v2.md")
    r2 = svc.embed_document("user", "alice", "D1", 2, "greenhouse-policy.md")
    items = svc.collection_items("user_alice", "D1")
    print("UC-2:", r2, "| ids:", items["ids"])
    assert {m["version"] for m in items["metadatas"]} == {2}
    assert all(i.startswith("D1:v2:") for i in items["ids"])
    text = "\n".join(items["documents"])
    assert "05:15" in text and "Petra Vlasic" in text and "06:30" not in text

    seq = [e for e in events(caplog) if e in EVENTS]
    print("events:", seq)
    assert seq == EVENTS + EVENTS


def test_each_stored_chunk_is_logged_with_size_and_preview(chroma_client, fake_ef, backend, caplog):
    caplog.set_level("INFO")
    svc = EmbeddingService(chroma_client, fake_ef, backend)
    svc.embed_document("user", "alice", "D1", 1, "greenhouse-policy.md")
    items = svc.collection_items("user_alice", "D1")
    lines = [r.getMessage() for r in caplog.records if "event=embedding.chunk " in r.getMessage()]
    assert len(lines) == len(items["ids"])
    for chunk_id, text in zip(items["ids"], items["documents"]):
        preview = " ".join(text.split())[:80]
        assert f'event=embedding.chunk id={chunk_id} chars={len(text)} preview="{preview}"' in lines


P2_ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p2-parsers"


def test_strategy_follows_file_type(chroma_client, fake_ef):
    backend = FakeBackendClient({"P1": (P2_ASSETS / "quarterly-safety-report.pdf").read_bytes()})
    svc = EmbeddingService(chroma_client, fake_ef, backend)
    svc.embed_document("user", "alice", "P1", 1, "quarterly-safety-report.pdf")
    items = svc.collection_items("user_alice", "P1")
    print("pdf ->", {m["strategy"] for m in items["metadatas"]}, sorted(items["ids"]))
    assert {m["strategy"] for m in items["metadatas"]} == {"recursive_paragraph"}
    n = len(items["ids"])
    assert n >= 1
    assert sorted(items["ids"]) == sorted(f"P1:v1:{i}" for i in range(n))
    assert len(set(items["ids"])) == n
    md = EmbeddingService(chroma_client, fake_ef, FakeBackendClient({"M1": (P2_ASSETS / "drone-maintenance-guide.md").read_bytes()}))
    md.embed_document("user", "alice", "M1", 1, "drone-maintenance-guide.md")
    assert {m["strategy"] for m in md.collection_items("user_alice", "M1")["metadatas"]} == {"recursive_section"}


def test_fetch_failure_keeps_previous_version(chroma_client, fake_ef, backend):
    svc = EmbeddingService(chroma_client, fake_ef, backend)
    svc.embed_document("user", "alice", "D1", 1, "greenhouse-policy.md")
    del backend.files["D1"]
    with pytest.raises(BackendError):
        svc.embed_document("user", "alice", "D1", 2, "greenhouse-policy.md")
    assert {m["version"] for m in svc.collection_items("user_alice", "D1")["metadatas"]} == {1}


def test_core_document_goes_to_core_kb(chroma_client, fake_ef, asset_bytes):
    backend = FakeBackendClient({"H1": asset_bytes("core-kb/tessellate-holidays.md")})
    svc = EmbeddingService(chroma_client, fake_ef, backend)
    r = svc.embed_document("core", "", "H1", 1, "tessellate-holidays.md", source_user_id="carol")
    meta = svc.collection_items("core_kb", "H1")["metadatas"][0]
    assert r["collection"] == "core_kb" and (meta["owner_type"], meta["owner_id"]) == ("core", "")
    assert backend.calls == [("H1", "carol")]


def test_unknown_collection_and_bad_owner(chroma_client, fake_ef, backend):
    svc = EmbeddingService(chroma_client, fake_ef, backend)
    assert svc.collection_items("user_nobody") is None
    with pytest.raises(ValueError):
        svc.embed_document("team", "x", "D1", 1, "a.md")
