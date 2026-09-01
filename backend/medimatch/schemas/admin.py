"""Schemas for the traditional back-office API."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from medimatch.schemas.user import UserResponse


class AdminDashboardResponse(BaseModel):
    total_users: int = Field(ge=0)
    active_users: int = Field(ge=0)
    inactive_users: int = Field(ge=0)
    admin_users: int = Field(ge=0)
    published_medicine_records: int = Field(ge=0)
    rag_management_enabled: Literal[False] = False


class AdminUserListResponse(BaseModel):
    items: list[UserResponse]
    total: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1)
    query: str | None


class AdminUserStatusUpdate(BaseModel):
    is_active: bool


class AdminAuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_user_id: UUID | None
    target_user_id: UUID | None
    action: str
    details: dict[str, object]
    created_at: datetime
