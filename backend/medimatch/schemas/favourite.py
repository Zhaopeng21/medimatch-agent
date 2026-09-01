"""Schemas for user-owned NZ medicine favourites."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from medimatch.schemas.medicine import MedicineCatalogItem


class FavouriteCreate(BaseModel):
    active_ingredient: str = Field(min_length=1, max_length=100)


class FavouriteResponse(BaseModel):
    id: UUID
    medicine: MedicineCatalogItem
    created_at: datetime


class FavouriteListResponse(BaseModel):
    items: list[FavouriteResponse]
    total: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1)
    query: str | None
