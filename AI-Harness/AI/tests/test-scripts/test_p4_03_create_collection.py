import pytest
from ai_service.vectorstore.chroma_ops import create_collection, open_collection


def test_create_collection_uses_cosine(chroma_client, fake_ef):
    col = create_collection(chroma_client, "products", fake_ef)
    print("name:", col.name, "| space:", col.configuration["hnsw"]["space"], "| count:", col.count())
    assert col.name == "products"
    assert col.configuration["hnsw"]["space"] == "cosine"
    assert col.count() == 0


def test_create_twice_fails_but_open_is_idempotent(chroma_client, fake_ef):
    create_collection(chroma_client, "products", fake_ef)
    with pytest.raises(Exception):                      # chromadb InternalError: already exists
        create_collection(chroma_client, "products", fake_ef)
    assert open_collection(chroma_client, "products", fake_ef).name == "products"
