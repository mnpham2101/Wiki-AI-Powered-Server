# AI/tests/test-scripts/test_p4_20_live_embedding.py
import pytest
from conftest import FakeBackendClient

from ai_service.config import get_settings
from ai_service.vectorstore.client import connect
from ai_service.vectorstore.service import EmbeddingService
from ai_service.vectorstore.store import UserDocumentStore

_settings = get_settings()   # importing config loads AI-Harness/.env
pytestmark = [pytest.mark.live,
              pytest.mark.skipif(not (_settings.llm_base_url and _settings.embedding_api_key),
                                 reason="LLM_BASE_URL or EMBEDDING_API_KEY not set")]
QUESTION = "What time are the tomato beds watered?"


def test_real_embeddings_follow_the_replaced_version(tmp_path, asset_bytes):
    client = connect(tmp_path / "chroma")
    backend = FakeBackendClient({"D1": asset_bytes("alice/greenhouse-policy-v1.md")})
    svc = EmbeddingService(client, None, backend)                     # None -> real embedding function

    svc.embed_document("user", "alice", "D1", 1, "greenhouse-policy.md")
    store = UserDocumentStore(client, "alice")
    top1 = store.query(QUESTION, n_results=1)[0]
    dims = len(store.collection.get(ids=[top1["id"]], include=["embeddings"])["embeddings"][0])
    print(f"v1 top: {top1['distance']:.3f} | {top1['id']} | dims={dims}\n{top1['document']}")
    assert dims > 0
    assert "06:30" in top1["document"]

    backend.files["D1"] = asset_bytes("alice/greenhouse-policy-v2.md")
    svc.embed_document("user", "alice", "D1", 2, "greenhouse-policy.md")
    top2 = store.query(QUESTION, n_results=1)[0]
    print(f"v2 top: {top2['distance']:.3f} | {top2['id']}\n{top2['document']}")
    assert "05:15" in top2["document"] and top2["metadata"]["version"] == 2
