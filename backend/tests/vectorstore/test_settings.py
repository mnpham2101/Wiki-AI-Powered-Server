from app.vectorstore.settings import VectorStoreSettings


def test_defaults():
    s = VectorStoreSettings.from_env({})
    assert s.embedding_model == "text-embedding-3-small"
    assert s.embedding_dim == 1536
    assert s.vector_db_path.replace("\\", "/").endswith("data/vector_db")
    assert s.openai_api_key == ""


def test_reads_environment():
    s = VectorStoreSettings.from_env({"OPENAI_API_KEY": "k", "EMBEDDING_MODEL": "m",
                                      "EMBEDDING_DIM": "8", "VECTOR_DB_PATH": ":memory:"})
    assert (s.openai_api_key, s.embedding_model, s.embedding_dim, s.vector_db_path) == ("k", "m", 8, ":memory:")
