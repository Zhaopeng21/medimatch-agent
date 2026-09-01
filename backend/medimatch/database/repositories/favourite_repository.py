"""Persistence operations for user-owned medicine favourites."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from medimatch.database.models.medicine_favourite import MedicineFavourite


def create_favourite(db: Session, *, user_id: UUID, ingredient: str) -> MedicineFavourite:
    favourite = MedicineFavourite(user_id=user_id, medicine_ingredient=ingredient)
    db.add(favourite)
    db.commit()
    db.refresh(favourite)
    return favourite


def get_favourite(db: Session, *, favourite_id: UUID, user_id: UUID) -> MedicineFavourite | None:
    return db.scalar(
        select(MedicineFavourite).where(
            MedicineFavourite.id == favourite_id,
            MedicineFavourite.user_id == user_id,
        )
    )


def list_favourites(
    db: Session,
    *,
    user_id: UUID,
    query: str | None,
    offset: int,
    limit: int,
) -> tuple[list[MedicineFavourite], int]:
    statement = select(MedicineFavourite).where(MedicineFavourite.user_id == user_id)
    count_statement = select(func.count()).select_from(MedicineFavourite).where(
        MedicineFavourite.user_id == user_id
    )
    term = (query or "").strip()
    if term:
        condition = MedicineFavourite.medicine_ingredient.ilike(f"%{term}%")
        statement = statement.where(condition)
        count_statement = count_statement.where(condition)
    total = db.scalar(count_statement) or 0
    items = list(
        db.scalars(
            statement.order_by(MedicineFavourite.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total
