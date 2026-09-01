"""Business rules for user registration and authentication."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from medimatch.core.security import hash_password, verify_password
from medimatch.database.models.user import User
from medimatch.database.repositories.user_repository import (
    create_user,
    get_user_by_email,
)
from medimatch.schemas.user import UserCreate, UserProfileUpdate


class EmailAlreadyRegisteredError(Exception):
    """Raised when registration uses an existing email address."""


class InvalidCurrentPasswordError(Exception):
    """Raised when a sensitive account change has the wrong password."""


class PasswordReuseError(Exception):
    """Raised when the replacement password equals the existing password."""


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


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    """Return the user when both the normalized email and password match."""
    normalized_email = email.strip().lower()
    user = get_user_by_email(db, normalized_email)

    if user is None or not verify_password(password, user.password_hash):
        return None

    return user


def update_profile(db: Session, user: User, payload: UserProfileUpdate) -> User:
    normalized_name = payload.display_name.strip() if payload.display_name else None
    user.display_name = normalized_name or None
    db.commit()
    db.refresh(user)
    return user


def change_password(
    db: Session,
    user: User,
    *,
    current_password: str,
    new_password: str,
) -> None:
    if not verify_password(current_password, user.password_hash):
        raise InvalidCurrentPasswordError
    if verify_password(new_password, user.password_hash):
        raise PasswordReuseError
    user.password_hash = hash_password(new_password)
    db.commit()


def deactivate_account(db: Session, user: User, *, password: str) -> None:
    if not verify_password(password, user.password_hash):
        raise InvalidCurrentPasswordError
    user.is_active = False
    db.commit()
