"""Database operations used by the traditional admin back office."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from medimatch.database.models.admin_audit_log import AdminAuditLog
from medimatch.database.models.feedback import Feedback
from medimatch.database.models.user import User


def count_users(db: Session) -> tuple[int, int, int, int]:
    total = db.scalar(select(func.count()).select_from(User)) or 0
    active = db.scalar(
        select(func.count()).select_from(User).where(User.is_active.is_(True))
    ) or 0
    admins = db.scalar(
        select(func.count()).select_from(User).where(User.role == "admin")
    ) or 0
    return total, active, total - active, admins


def count_feedback_by_status(db: Session) -> tuple[int, int, int]:
    counts = dict(
        db.execute(
            select(Feedback.status, func.count())
            .group_by(Feedback.status)
        ).all()
    )
    return (
        counts.get("pending", 0),
        counts.get("in_progress", 0),
        counts.get("resolved", 0),
    )


def list_users(
    db: Session,
    *,
    query: str | None,
    offset: int,
    limit: int,
) -> tuple[list[User], int]:
    statement = select(User)
    count_statement = select(func.count()).select_from(User)
    term = (query or "").strip()
    if term:
        condition = or_(
            User.email.ilike(f"%{term}%"),
            User.display_name.ilike(f"%{term}%"),
        )
        statement = statement.where(condition)
        count_statement = count_statement.where(condition)
    total = db.scalar(count_statement) or 0
    users = list(
        db.scalars(
            statement.order_by(User.created_at.desc()).offset(offset).limit(limit)
        )
    )
    return users, total


def list_audit_logs(db: Session, *, limit: int) -> list[AdminAuditLog]:
    return list(
        db.scalars(
            select(AdminAuditLog)
            .order_by(AdminAuditLog.created_at.desc())
            .limit(limit)
        )
    )


def list_feedback(
    db: Session,
    *,
    query: str | None,
    feedback_status: str | None,
    category: str | None,
    offset: int,
    limit: int,
) -> tuple[list[tuple[Feedback, User]], int]:
    statement = select(Feedback, User).join(User, Feedback.user_id == User.id)
    count_statement = select(func.count()).select_from(Feedback).join(
        User,
        Feedback.user_id == User.id,
    )
    conditions = []
    term = (query or "").strip()
    if term:
        conditions.append(
            or_(
                Feedback.message.ilike(f"%{term}%"),
                User.email.ilike(f"%{term}%"),
                User.display_name.ilike(f"%{term}%"),
            )
        )
    if feedback_status:
        conditions.append(Feedback.status == feedback_status)
    if category:
        conditions.append(Feedback.category == category)
    if conditions:
        statement = statement.where(*conditions)
        count_statement = count_statement.where(*conditions)

    total = db.scalar(count_statement) or 0
    rows = db.execute(
        statement.order_by(Feedback.created_at.desc()).offset(offset).limit(limit)
    ).all()
    return [(row[0], row[1]) for row in rows], total


def get_feedback_with_submitter(
    db: Session,
    *,
    feedback_id: UUID,
) -> tuple[Feedback, User] | None:
    row = db.execute(
        select(Feedback, User)
        .join(User, Feedback.user_id == User.id)
        .where(Feedback.id == feedback_id)
    ).first()
    return (row[0], row[1]) if row else None
