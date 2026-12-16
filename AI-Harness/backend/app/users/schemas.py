from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["system_admin", "knowledge_curator", "workspace_admin", "editor", "viewer"]


class UserCreate(BaseModel):
    user_id: str
    display_name: str = Field(min_length=1, max_length=80)
    role: Role = "viewer"


class UserOut(BaseModel):
    user_id: str
    display_name: str
    role: Role
    workspace_path: str
    created_at: str
