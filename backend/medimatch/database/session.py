"""Shared PostgreSQL connection and request-scoped database sessions."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from medimatch.core.config import DATABASE_URL


if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is not configured. Copy .env.example to .env and set it."
    )


engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """Base class inherited by every MediMatch ORM model."""


def get_db() -> Generator[Session, None, None]:
    """Provide one database session to a FastAPI request, then close it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
