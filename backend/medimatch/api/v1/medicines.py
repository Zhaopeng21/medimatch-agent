"""Authenticated read-only endpoints for the NZ medicine catalogue."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from medimatch.api.dependencies import get_current_user
from medimatch.database.models.user import User
from medimatch.schemas.medicine import MedicineCatalogItem, MedicineCatalogResponse
from medimatch.services.medicine_catalog_service import (
    EVIDENCE_NOTICE,
    get_medicine,
    search_medicine_catalogue,
)


router = APIRouter(prefix="/medicines", tags=["medicines"])


@router.get("", response_model=MedicineCatalogResponse)
def list_medicines(
    current_user: Annotated[User, Depends(get_current_user)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> MedicineCatalogResponse:
    del current_user
    matches = search_medicine_catalogue(q)
    return MedicineCatalogResponse(
        items=matches[offset : offset + limit],
        total=len(matches),
        offset=offset,
        limit=limit,
        query=q.strip() if q and q.strip() else None,
        evidence_notice=EVIDENCE_NOTICE,
    )


@router.get("/{ingredient}", response_model=MedicineCatalogItem)
def medicine_detail(
    ingredient: str,
    current_user: Annotated[User, Depends(get_current_user)],
) -> MedicineCatalogItem:
    del current_user
    medicine = get_medicine(ingredient)
    if medicine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medicine was not found in the curated NZ catalogue.",
        )
    return medicine
