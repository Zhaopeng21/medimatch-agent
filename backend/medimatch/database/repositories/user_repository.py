"""Database operations for user accounts."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from medimatch.database.models.user import User


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def create_user(
    db: Session,
    *,
    email: str,
    password_hash: str,
    display_name: str | None,
) -> User:
    user = User(
        email=email,
        password_hash=password_hash,
        display_name=display_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
