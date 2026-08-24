"""Business rules for user registration."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from medimatch.core.security import hash_password
from medimatch.database.models.user import User
from medimatch.database.repositories.user_repository import (
    create_user,
    get_user_by_email,
)
from medimatch.schemas.user import UserCreate


class EmailAlreadyRegisteredError(Exception):
    """Raised when registration uses an existing email address."""


def register_user(db: Session, payload: UserCreate) -> User:
    normalized_email = str(payload.email).strip().lower()

    if get_user_by_email(db, normalized_email) is not None:
        raise EmailAlreadyRegisteredError

    try:
        return create_user(
            db,
            email=normalized_email,
            password_hash=hash_password(payload.password),
            display_name=payload.display_name,
        )
    except IntegrityError as error:
        db.rollback()
        raise EmailAlreadyRegisteredError from error
