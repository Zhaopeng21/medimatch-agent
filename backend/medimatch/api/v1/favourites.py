"""Authenticated CRUD endpoints for user-owned medicine favourites."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from medimatch.api.dependencies import get_current_user
from medimatch.database.models.user import User
from medimatch.database.repositories.favourite_repository import list_favourites
from medimatch.database.session import get_db
from medimatch.schemas.favourite import (
    FavouriteCreate,
    FavouriteListResponse,
    FavouriteResponse,
)
from medimatch.services.favourite_service import (
    FavouriteAlreadyExistsError,
    FavouriteMedicineNotFoundError,
    FavouriteNotFoundError,
    add_favourite,
    remove_favourite,
)
from medimatch.services.medicine_catalog_service import get_medicine


router = APIRouter(prefix="/favourites", tags=["favourites"])


def _response_for(favourite) -> FavouriteResponse:
    medicine = get_medicine(favourite.medicine_ingredient)
    if medicine is None:
        raise RuntimeError("A favourite references a missing frozen catalogue record.")
    return FavouriteResponse(
        id=favourite.id,
        medicine=medicine,
        created_at=favourite.created_at,
    )


@router.post("", response_model=FavouriteResponse, status_code=status.HTTP_201_CREATED)
def create_user_favourite(
    payload: FavouriteCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> FavouriteResponse:
    try:
        favourite = add_favourite(
            db,
            user_id=current_user.id,
            ingredient=payload.active_ingredient,
        )
    except FavouriteMedicineNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medicine was not found in the frozen NZ catalogue.",
        ) from error
    except FavouriteAlreadyExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Medicine is already in your favourites.",
        ) from error
    return _response_for(favourite)


@router.get("", response_model=FavouriteListResponse)
def read_user_favourites(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> FavouriteListResponse:
    favourites, total = list_favourites(
        db,
        user_id=current_user.id,
        query=q,
        offset=offset,
        limit=limit,
    )
    return FavouriteListResponse(
        items=[_response_for(favourite) for favourite in favourites],
        total=total,
        offset=offset,
        limit=limit,
        query=q.strip() if q and q.strip() else None,
    )


@router.delete("/{favourite_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user_favourite(
    favourite_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    try:
        remove_favourite(db, user_id=current_user.id, favourite_id=favourite_id)
    except FavouriteNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Favourite was not found.",
        ) from error
