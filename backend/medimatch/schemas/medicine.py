"""Public response schemas for the curated NZ medicine catalogue."""

from pydantic import BaseModel, Field


class MedicineCatalogItem(BaseModel):
    active_ingredient: str
    nz_classification: str
    classification_conditions: list[str]
    product_examples: list[str]
    formulations: list[str]
    source_urls: list[str]
    last_verified: str


class MedicineCatalogResponse(BaseModel):
    items: list[MedicineCatalogItem]
    total: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1)
    query: str | None
    evidence_notice: str
