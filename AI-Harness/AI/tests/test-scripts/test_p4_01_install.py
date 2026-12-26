import chromadb
from chromadb.utils import embedding_functions


def test_chromadb_1x_installed():
    print("chromadb version:", chromadb.__version__)
    assert int(chromadb.__version__.split(".")[0]) >= 1


def test_openai_embedding_function_available():
    # Chroma §1.3 uses this class; the real one is built by P1B's get_chroma_embedding_function()
    assert hasattr(embedding_functions, "OpenAIEmbeddingFunction")
