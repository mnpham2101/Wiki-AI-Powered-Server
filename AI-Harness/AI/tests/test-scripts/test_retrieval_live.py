import chromadb
import pytest
from p5_corpus import load_queries, seed, show
from ai_service.config import get_settings
from ai_service.retrieval import retrieve

pytestmark = pytest.mark.live
CASES = {q["id"]: q for q in load_queries()}


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    s = get_settings()
    if not s.llm_base_url or not s.embedding_api_key:
        pytest.skip("LLM_BASE_URL or EMBEDDING_API_KEY not set")
    from ai_service.llm.client import get_chroma_embedding_function
    ef = get_chroma_embedding_function()
    client = chromadb.PersistentClient(path=str(tmp_path_factory.mktemp("p5-live")))
    seed(client, ef)                                 # 11 chunks -> one embeddings call per collection
    return client, ef


def run(case, live):
    client, ef = live
    res = retrieve(case["user_id"], case["query"], case["strategy"], case["k"],
                   where=case.get("where"), client=client, embedding_function=ef)
    show(case["id"], case["user_id"], case["strategy"], case["query"], res)
    return res


def test_dense_finds_paraphrase_without_shared_words(live):
    assert run(CASES["P2"], live)[0].metadata["chunk_id"] == "c0de00000001:v1:1"


def test_sparse_misses_the_same_paraphrase(live):
    assert run(CASES["P1"], live) == []


def test_sparse_finds_rare_code_dense_is_informational(live):
    assert run(CASES["S1"], live)[0].metadata["chunk_id"] == "a11ce0000001:v1:0"
    run({**CASES["S1"], "id": "S1-dense", "strategy": "dense"}, live)   # printed only, not asserted
