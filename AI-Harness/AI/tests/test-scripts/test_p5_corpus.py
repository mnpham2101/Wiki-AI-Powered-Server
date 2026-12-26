from p5_corpus import load_corpus, load_queries, p5_client, p5_ef  # noqa: F401

ALLOWED = (str, int, float, bool)


def test_chunk_ids_and_metadata_follow_phase0_contract():
    for data in load_corpus():
        for c in data["chunks"]:
            m = c["metadata"]
            assert c["id"] == f"{m['doc_id']}:v{m['version']}:{m['chunk_index']}"
            assert all(isinstance(v, ALLOWED) for v in m.values())
            assert (m["owner_type"], m["owner_id"]) == (data["owner_type"], data["owner_id"])


def test_every_expected_top_is_inside_the_users_scope():
    owner_of = {c["id"]: d["owner_id"] or "core" for d in load_corpus() for c in d["chunks"]}
    for q in load_queries():
        if q["expected_top"]:
            assert owner_of[q["expected_top"]] in (q["user_id"], "core"), q["id"]


def test_seed_creates_three_collections(p5_client):
    counts = {name: p5_client.get_collection(name).count()
              for name in ("user_alice", "user_bob", "core_kb")}
    print("\n", counts)
    assert counts == {"user_alice": 4, "user_bob": 3, "core_kb": 4}
