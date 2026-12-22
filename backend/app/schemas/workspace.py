from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

WorkspaceRole = Literal["owner", "editor", "approver", "viewer"]


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    industry: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class WorkspaceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    industry: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class WorkspaceResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    industry: str | None
    description: str | None
    role: WorkspaceRole
    created_at: datetime
    updated_at: datetime


class WorkspaceMemberAddRequest(BaseModel):
    email: EmailStr
    role: WorkspaceRole = "viewer"


class WorkspaceMemberResponse(BaseModel):
    id: UUID
    user_id: UUID
    email: EmailStr
    full_name: str
    role: WorkspaceRole
    created_at: datetime
