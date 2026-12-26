import pytest
from p5_corpus import p5_client, p5_ef, show  # noqa: F401
from ai_service.retrieval import retrieve

PROBES = ["ZX-4471", "QV-9032", "drone batteries", "spectrometer lamp", "vacation cabin Bergen",
          "Brightwater Lisbon", "Tromso purchase order"]
DOC_PREFIX = {"alice": "a11ce", "bob": "b0b"}


def test_retrieve_logs_done_event(p5_client, p5_ef, caplog):
    caplog.set_level("INFO", logger="ai.retrieval")
    retrieve("alice", "ZX-4471", "sparse", 3, client=p5_client, embedding_function=p5_ef)
    print("\n" + caplog.text)
    assert ("event=retrieve.done strategy=sparse user=alice k=3 results=1 user_hits=1 core_hits=0 "
            "top=a11ce0000001:v1:0 top_score=1.472") in caplog.text
    assert "ZX-4471" not in caplog.text.replace("top=a11ce0000001:v1:0", "")   # the query text is never logged


@pytest.mark.parametrize("args", [
    ("alice", "q", "hybrid", 3), ("alice", "q", "dense", 0), ("alice", "q", "dense", 21),
    ("alice", "   ", "dense", 3), ("Bob!", "q", "dense", 3),
])
def test_retrieve_rejects_bad_input(args, p5_client, p5_ef):
    with pytest.raises(ValueError):
        retrieve(*args, client=p5_client, embedding_function=p5_ef)


@pytest.mark.parametrize("strategy", ["dense", "sparse"])
@pytest.mark.parametrize("user,other", [("alice", "bob"), ("bob", "alice")])
def test_isolation_user_never_sees_other_users_chunks(strategy, user, other, p5_client, p5_ef):
    for probe in PROBES:
        results = retrieve(user, probe, strategy, 5, client=p5_client, embedding_function=p5_ef)
        assert all(r.metadata["owner_id"] in (user, "") for r in results), probe
        assert not any(r.metadata["chunk_id"].startswith(DOC_PREFIX[other]) for r in results), probe
        assert all(r.metadata["owner_type"] in ("user", "core") for r in results)


@pytest.mark.parametrize("strategy", ["dense", "sparse"])
@pytest.mark.parametrize("user", ["alice", "bob"])
def test_core_chunk_is_visible_to_every_user(strategy, user, p5_client, p5_ef):
    results = retrieve(user, "paid vacation days", strategy, 3, client=p5_client, embedding_function=p5_ef)
    show("CORE", user, strategy, "paid vacation days", results)
    assert results[0].metadata["chunk_id"] == "c0de00000001:v1:0"
    assert results[0].metadata["owner_type"] == "core"


@pytest.mark.parametrize("strategy", ["dense", "sparse"])
def test_malformed_where_becomes_value_error(strategy, p5_client, p5_ef):
    with pytest.raises(ValueError, match="invalid where filter"):
        retrieve("alice", "x", strategy, 3, where={"$bogus": 1}, client=p5_client, embedding_function=p5_ef)
