"""Phase 5 test corpus: loader, pytest fixtures, print/assert helpers (not a test module)."""
import json
from pathlib import Path

import chromadb
import pytest

from ai_service.llm.fakes import FakeEmbeddingFunction

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p5-retrieval"
CORPUS_FILES = ("alice.json", "bob.json", "core.json")


def load_corpus() -> list[dict]:
    return [json.loads((ASSETS / f).read_text(encoding="utf-8")) for f in CORPUS_FILES]


def load_queries() -> list[dict]:
    return json.loads((ASSETS / "queries.json").read_text(encoding="utf-8"))["queries"]


def seed(client, embedding_function) -> None:
    """Create user_alice, user_bob, core_kb the way P4 does (cosine space), then add the chunks."""
    for data in load_corpus():
        col = client.get_or_create_collection(
            name=data["collection"],
            embedding_function=embedding_function,
            configuration={"hnsw": {"space": "cosine"}},
        )
        chunks = data["chunks"]
        col.add(
            ids=[c["id"] for c in chunks],
            documents=[c["content"] for c in chunks],
            metadatas=[c["metadata"] for c in chunks],
        )


@pytest.fixture(scope="module")
def p5_ef():
    return FakeEmbeddingFunction()


@pytest.fixture(scope="module")
def p5_client(tmp_path_factory, p5_ef):
    # PersistentClient on a fresh tmp dir: EphemeralClient instances share state inside one process.
    client = chromadb.PersistentClient(path=str(tmp_path_factory.mktemp("p5-chroma")))
    seed(client, p5_ef)
    return client


def show(case_id: str, user: str, strategy: str, query: str, results) -> None:
    print(f"\n[{case_id}] user={user} strategy={strategy} query={query!r}")
    if not results:
        print("    (no results)")
    for i, r in enumerate(results, 1):
        m = r.metadata
        print(f"    {i}. {r.score:7.3f}  {m['owner_type']:<4}  {m['chunk_id']:<19}  {r.content[:56].replace(chr(10), ' ')}")


def assert_case(case: dict, results) -> None:
    if case["expected_top"] is None:
        assert results == [], f"{case['id']}: expected no results"
        return
    assert len(results) <= case["k"]
    assert results[0].metadata["chunk_id"] == case["expected_top"], case["why"]
    assert results[0].metadata["owner_type"] == case["owner_type"]
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)
    for key, value in (case.get("where") or {}).items():
        assert all(r.metadata[key] == value for r in results)
