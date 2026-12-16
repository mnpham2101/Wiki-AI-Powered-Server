from typing import Literal

from pydantic import BaseModel


class DocumentOut(BaseModel):
    doc_id: str
    owner_id: str
    filename: str
    version: int
    doc_version: str | None = None
    size_bytes: int
    status: Literal["uploaded", "embedded", "failed"]
    path: str
    created_at: str
    updated_at: str
