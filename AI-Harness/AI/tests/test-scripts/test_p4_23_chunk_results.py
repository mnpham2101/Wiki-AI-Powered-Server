"""P4-23: inspect the chunks that actually end up in Chroma (size, order, overlap, metadata, retrieval)."""
import pytest
from conftest import P4_ASSETS, FakeBackendClient

from ai_service.vectorstore.client import connect
from ai_service.vectorstore.service import EmbeddingService
from ai_service.vectorstore.store import UserDocumentStore

MD = "alice/greenhouse-policy-v1.md"
PDF = "../p2-parsers/quarterly-safety-report.pdf"
FACTS = ["06:30", "12 litres", "Hydra-7", "20 minutes", "Orin Castellano", "09:00"]


@pytest.fixture
def run(tmp_path, fake_ef):
    n = [0]

    def _run(rel, filename, **kw):
        n[0] += 1
        client = connect(tmp_path / f"chroma_{n[0]}")
        backend = FakeBackendClient({"D1": (P4_ASSETS / rel).read_bytes()})
        EmbeddingService(client, fake_ef, backend).embed_document("user", "alice", "D1", 1, filename, **kw)
        store = UserDocumentStore(client, "alice", fake_ef)
        got = store.get_document("D1")
        print(f"\n--- {filename} {kw}: {len(got['ids'])} chunks")
        for i, d, m in zip(got["ids"], got["documents"], got["metadatas"]):
            print(f"{i} len={len(d)} page={m['page']} section={m['section']!r} {d[:50]!r}")
        got["store"] = store
        return got
    return _run


def test_every_chunk_within_chunk_size(run):
    got = run(MD, "g.md", chunk_size=200, chunk_overlap=0)
    # Every source line is < 100 chars, so nothing is unsplittable and the bound must hold.
    assert max(len(d) for d in got["documents"]) <= 200


def test_smaller_size_gives_at_least_as_many_chunks(run):
    n100 = len(run(MD, "g.md", chunk_size=100, chunk_overlap=0)["ids"])
    n200 = len(run(MD, "g.md", chunk_size=200, chunk_overlap=0)["ids"])
    ndef = len(run(MD, "g.md")["ids"])
    print("counts 100/200/default:", n100, n200, ndef)
    assert n100 >= n200 >= ndef
    assert n200 > ndef


def test_sections_land_in_separate_chunks_with_heading_metadata(run):
    got = run(MD, "g.md", chunk_size=200, chunk_overlap=0)
    docs, metas = got["documents"], got["metadatas"]
    assert not any("06:30" in d and "Hydra-7" in d for d in docs)
    assert not any("Hydra-7" in d and "Orin Castellano" in d for d in docs)
    for fact, heading in [("06:30", "## Watering schedule"), ("Hydra-7", "## Sensors"),
                          ("Orin Castellano", "## Responsible people")]:
        hits = [m for d, m in zip(docs, metas) if fact in d]
        assert hits and all(m["section"] == heading for m in hits)
        assert all(d.startswith(heading) for d, m in zip(docs, metas) if m["section"] == heading)


@pytest.mark.parametrize("rel,filename,kw", [
    (MD, "g.md", dict(chunk_size=100, chunk_overlap=0)),
    (PDF, "q.pdf", dict(chunk_size=80, chunk_overlap=20)),
])
def test_ids_and_chunk_index_are_contiguous(run, rel, filename, kw):
    got = run(rel, filename, **kw)
    n = len(got["ids"])
    assert n >= 3
    assert [m["chunk_index"] for m in got["metadatas"]] == list(range(n))
    assert got["ids"] == [f"D1:v1:{i}" for i in range(n)]
    if filename.endswith(".pdf"):
        pages = [m["page"] for m in got["metadatas"]]
        assert pages == sorted(pages) and len(set(pages)) == 3


def test_no_key_fact_is_lost_or_cut(run):
    got = run(MD, "g.md", chunk_size=200, chunk_overlap=0)
    for fact in FACTS:
        assert any(fact in d for d in got["documents"]), fact


def test_overlap_shares_text_between_neighbours_on_same_page(run):
    def shared(got):
        out = []
        for (a, ma), (b, mb) in zip(zip(got["documents"], got["metadatas"]),
                                    list(zip(got["documents"], got["metadatas"]))[1:]):
            if ma["page"] != mb["page"]:
                continue
            k = max((k for k in range(1, min(len(a), len(b)) + 1) if a.endswith(b[:k])), default=0)
            out.append(k)
        return out
    with_overlap = shared(run(PDF, "q.pdf", chunk_size=100, chunk_overlap=50))
    without = shared(run(PDF, "q.pdf", chunk_size=100, chunk_overlap=0))
    print("shared suffix/prefix lengths:", with_overlap, "vs", without)
    # A few characters can match by coincidence (e.g. a repeated word), so require a real overlap.
    assert max(with_overlap) >= 10
    assert max(without) < 10


@pytest.mark.parametrize("rel,filename,strategy", [(MD, "g.md", "recursive_section"),
                                                    (PDF, "q.pdf", "recursive_paragraph")])
def test_metadata_on_every_chunk(run, rel, filename, strategy):
    got = run(rel, filename, chunk_size=100, chunk_overlap=0)
    for m in got["metadatas"]:
        assert m["strategy"] == strategy
        assert (m["doc_id"], m["version"], m["owner_type"], m["owner_id"], m["source"]) == \
               ("D1", 1, "user", "alice", filename)


def test_small_chunks_retrieve_the_watering_chunk(run):
    got = run(MD, "g.md", chunk_size=200, chunk_overlap=0)
    hits = got["store"].query("tomato beds watered every day", n_results=1)
    print("top hit:", hits[0])
    assert "06:30" in hits[0]["document"]
