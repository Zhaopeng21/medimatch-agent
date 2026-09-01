"""Schemas for explicitly submitted product feedback."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


FeedbackCategory = Literal[
    "general",
    "medicine_data",
    "ai_response",
    "map_result",
    "technical",
]
FeedbackStatus = Literal["pending", "in_progress", "resolved"]


class FeedbackCreate(BaseModel):
    category: FeedbackCategory
    message: str = Field(min_length=10, max_length=2000)


class FeedbackUpdate(BaseModel):
    category: FeedbackCategory
    message: str = Field(min_length=10, max_length=2000)


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category: FeedbackCategory
    message: str
    status: FeedbackStatus
    admin_response: str | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class FeedbackListResponse(BaseModel):
    items: list[FeedbackResponse]
    total: int = Field(ge=0)
