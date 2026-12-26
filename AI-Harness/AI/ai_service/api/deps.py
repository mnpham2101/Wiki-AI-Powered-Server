from functools import lru_cache

from chromadb.api import ClientAPI
from fastapi import Depends

from ai_service.backend_client import BackendClient
from ai_service.vectorstore.client import connect
from ai_service.vectorstore.service import EmbeddingService


@lru_cache
def get_chroma_client() -> ClientAPI:
    return connect()


def get_backend_client() -> BackendClient:
    return BackendClient()


def get_embedding_service(client: ClientAPI = Depends(get_chroma_client),
                          backend: BackendClient = Depends(get_backend_client)) -> EmbeddingService:
    return EmbeddingService(client, backend=backend)
