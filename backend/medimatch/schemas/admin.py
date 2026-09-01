"""Schemas for the traditional back-office API."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from medimatch.schemas.user import UserResponse
from medimatch.schemas.feedback import FeedbackCategory, FeedbackStatus


class AdminDashboardResponse(BaseModel):
    total_users: int = Field(ge=0)
    active_users: int = Field(ge=0)
    inactive_users: int = Field(ge=0)
    admin_users: int = Field(ge=0)
    published_medicine_records: int = Field(ge=0)
    pending_feedback: int = Field(ge=0)
    in_progress_feedback: int = Field(ge=0)
    resolved_feedback: int = Field(ge=0)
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


class AdminFeedbackSubmitterResponse(BaseModel):
    id: UUID
    email: str
    display_name: str | None


class AdminFeedbackResponse(BaseModel):
    id: UUID
    category: FeedbackCategory
    message: str
    status: FeedbackStatus
    admin_response: str | None
    handled_by_user_id: UUID | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
    submitter: AdminFeedbackSubmitterResponse


class AdminFeedbackListResponse(BaseModel):
    items: list[AdminFeedbackResponse]
    total: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1)
    query: str | None
    status: FeedbackStatus | None
    category: FeedbackCategory | None


class AdminFeedbackUpdate(BaseModel):
    status: FeedbackStatus
    admin_response: str | None = Field(default=None, max_length=2000)


class AdminFeedbackRemoval(BaseModel):
    reason: str = Field(min_length=10, max_length=500)
