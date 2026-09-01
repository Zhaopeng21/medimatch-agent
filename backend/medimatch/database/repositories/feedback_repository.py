"""Persistence operations for explicit user feedback."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from medimatch.database.models.feedback import Feedback


def create_feedback(db: Session, *, user_id: UUID, category: str, message: str) -> Feedback:
    feedback = Feedback(user_id=user_id, category=category, message=message)
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return feedback


def list_user_feedback(db: Session, *, user_id: UUID) -> tuple[list[Feedback], int]:
    total = db.scalar(
        select(func.count()).select_from(Feedback).where(Feedback.user_id == user_id)
    ) or 0
    items = list(
        db.scalars(
            select(Feedback)
            .where(Feedback.user_id == user_id)
            .order_by(Feedback.created_at.desc())
        )
    )
    return items, total


def get_user_feedback(db: Session, *, feedback_id: UUID, user_id: UUID) -> Feedback | None:
    return db.scalar(
        select(Feedback).where(Feedback.id == feedback_id, Feedback.user_id == user_id)
    )


def update_feedback(
    db: Session,
    *,
    feedback: Feedback,
    category: str,
    message: str,
) -> Feedback:
    feedback.category = category
    feedback.message = message
    db.commit()
    db.refresh(feedback)
    return feedback
