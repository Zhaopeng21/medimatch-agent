"""Business rules joining user favourites to the frozen medicine catalogue."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from medimatch.database.models.medicine_favourite import MedicineFavourite
from medimatch.database.repositories.favourite_repository import (
    create_favourite,
    get_favourite,
)
from medimatch.services.medicine_catalog_service import get_medicine


class FavouriteMedicineNotFoundError(Exception):
    pass


class FavouriteAlreadyExistsError(Exception):
    pass


class FavouriteNotFoundError(Exception):
    pass


def add_favourite(db: Session, *, user_id: UUID, ingredient: str) -> MedicineFavourite:
    medicine = get_medicine(ingredient)
    if medicine is None:
        raise FavouriteMedicineNotFoundError
    try:
        return create_favourite(
            db,
            user_id=user_id,
            ingredient=medicine.active_ingredient,
        )
    except IntegrityError as error:
        db.rollback()
        raise FavouriteAlreadyExistsError from error


def remove_favourite(db: Session, *, user_id: UUID, favourite_id: UUID) -> None:
    favourite = get_favourite(db, favourite_id=favourite_id, user_id=user_id)
    if favourite is None:
        raise FavouriteNotFoundError
    db.delete(favourite)
    db.commit()
