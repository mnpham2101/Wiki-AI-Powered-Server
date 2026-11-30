from app.vectorstore.settings import VectorStoreSettings

# Fake API key shapes used to verify format recognition in VectorStoreSettings.
# These are NOT real credentials — real keys live in .env (not committed).
_FAKE_OPENAI_KEY = "sk-1234567890abcdefghij"
_FAKE_GEMINI_AIZA_KEY = "AIzaSy1234567890abcdefghij"
_FAKE_GEMINI_AQ_KEY = "AQ.FAKE_TEST_KEY_NOT_REAL_xxxxxxxxxxxxxxxxxxxxxxxxxxx"


def test_defaults():
    s = VectorStoreSettings.from_env({})
    assert s.embedding_model == "text-embedding-3-small"
    assert s.embedding_dim == 3072
    assert s.vector_db_path.replace("\\", "/").endswith("data/vector_db")
    assert s.openai_api_key == ""


def test_reads_environment():
    s = VectorStoreSettings.from_env({
        "OPENAI_API_KEY": f"  {_FAKE_OPENAI_KEY}  ",
        "EMBEDDING_MODEL": "m",
        "EMBEDDING_DIM": "3072",
        "VECTOR_DB_PATH": ":memory:",
    })
    assert (s.openai_api_key, s.embedding_model, s.embedding_dim, s.vector_db_path) == (
        _FAKE_OPENAI_KEY, "m", 3072, ":memory:"
    )


def test_rejects_invalid_or_blank_keys():
    assert VectorStoreSettings.from_env({"OPENAI_API_KEY": "   "}).openai_api_key == ""
    assert VectorStoreSettings.from_env({"OPENAI_API_KEY": "not-a-key"}).openai_api_key == ""


def test_reads_gemini_environment():
    s = VectorStoreSettings.from_env({
        "GEMINI_API_KEY": f"  {_FAKE_GEMINI_AIZA_KEY}  ",
        "EMBEDDING_MODEL": "text-embedding-004",
        "EMBEDDING_DIM": "768",
        "VECTOR_DB_PATH": ":memory:",
    })
    assert s.gemini_api_key == _FAKE_GEMINI_AIZA_KEY
    assert s.openai_api_key == ""
    assert s.embedding_model == "gemini-embedding-001"
    assert s.embedding_dim == 768
    assert s.vector_db_path == ":memory:"


def test_uses_gemini_default_embedding_model_when_key_is_present():
    s = VectorStoreSettings.from_env({
        "GEMINI_API_KEY": _FAKE_GEMINI_AQ_KEY,
        "EMBEDDING_DIM": "768",
        "VECTOR_DB_PATH": ":memory:",
    })
    assert s.provider == "gemini"
    assert s.embedding_model == "gemini-embedding-001"


def test_reads_gemini_aq_key_format():
    s = VectorStoreSettings.from_env({
        "GEMINI_API_KEY": f"  {_FAKE_GEMINI_AQ_KEY}  ",
        "EMBEDDING_MODEL": "text-embedding-004",
        "EMBEDDING_DIM": "768",
        "VECTOR_DB_PATH": ":memory:",
    })
    assert s.gemini_api_key == _FAKE_GEMINI_AQ_KEY
    assert s.provider == "gemini"


def test_uses_gemini_model_names_when_provider_is_gemini():
    s = VectorStoreSettings.from_env({
        "GEMINI_API_KEY": _FAKE_GEMINI_AQ_KEY,
        "GEMINI_EMBEDDING_MODEL": "gemini-embedding-001",
        "GEMINI_CHAT_MODEL": "gemini-2.0-flash",
        "EMBEDDING_DIM": "768",
        "VECTOR_DB_PATH": ":memory:",
    })
    assert s.provider == "gemini"
    assert s.embedding_model == "gemini-embedding-001"
