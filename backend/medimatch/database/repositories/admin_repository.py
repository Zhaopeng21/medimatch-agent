"""Database operations used by the traditional admin back office."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from medimatch.database.models.admin_audit_log import AdminAuditLog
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
