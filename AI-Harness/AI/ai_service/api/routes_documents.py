from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from ai_service.api.deps import get_embedding_service
from ai_service.backend_client import BackendError
from ai_service.vectorstore.service import EmbeddingService, EmptyDocumentError

router = APIRouter(prefix="/ai")


class EmbedRequest(BaseModel):
    owner_type: Literal["user", "core"]
    owner_id: str = ""
    doc_id: str
    version: int
    filename: str
    source_user_id: str | None = None
    chunk_size: int | None = Field(default=None, ge=1)
    chunk_overlap: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _overlap_below_size(self):
        if self.chunk_size is not None and self.chunk_overlap is not None and self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


@router.post("/documents/embed")
def embed_document(req: EmbedRequest, svc: EmbeddingService = Depends(get_embedding_service)):
    try:
        return svc.embed_document(**req.model_dump())
    except BackendError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except (EmptyDocumentError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, owner_type: Literal["user", "core"], owner_id: str = "",
                    svc: EmbeddingService = Depends(get_embedding_service)):
    try:
        return {"deleted": svc.delete_document(owner_type, owner_id, doc_id)}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/collections")
def list_collections(svc: EmbeddingService = Depends(get_embedding_service)):
    return svc.list_collections()


@router.get("/collections/{name}/items")
def collection_items(name: str, doc_id: str | None = None, svc: EmbeddingService = Depends(get_embedding_service)):
    items = svc.collection_items(name, doc_id)
    if items is None:
        raise HTTPException(status_code=404, detail="collection not found")
    return items
