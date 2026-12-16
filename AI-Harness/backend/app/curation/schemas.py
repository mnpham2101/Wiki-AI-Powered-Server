from typing import Literal

from pydantic import BaseModel, Field


class CurationOut(BaseModel):
    doc_id: str
    owner_id: str
    filename: str
    version: int
    status: Literal["pending", "accepted", "rejected"]
    reviewer_id: str | None
    reason: str | None
    core_path: str | None
    core_version: str
    core_filename: str
    created_at: str
    reviewed_at: str | None


class ReviewRequestIn(BaseModel):
    core_version: str | None = Field(default=None, pattern=r"^\d+(\.\d+)*$", max_length=20)


class ReviewIn(BaseModel):
    reason: str = Field(default="", max_length=500)
