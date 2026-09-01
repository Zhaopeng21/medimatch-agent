"""Business rules for ordinary back-office administration."""

from uuid import UUID

from sqlalchemy.orm import Session

from medimatch.database.models.admin_audit_log import AdminAuditLog
from medimatch.database.models.user import User


class AdminTargetNotFoundError(Exception):
    pass


class AdminSelfModificationError(Exception):
    pass


def update_user_active_status(
    db: Session,
    *,
    actor: User,
    target_user_id: UUID,
    is_active: bool,
) -> User:
    target = db.get(User, target_user_id)
    if target is None:
        raise AdminTargetNotFoundError
    if target.id == actor.id:
        raise AdminSelfModificationError

    previous_status = target.is_active
    if previous_status == is_active:
        return target

    target.is_active = is_active
    db.add(
        AdminAuditLog(
            actor_user_id=actor.id,
            target_user_id=target.id,
            action="user.activated" if is_active else "user.deactivated",
            details={
                "previous_is_active": previous_status,
                "new_is_active": is_active,
                "target_email": target.email,
            },
        )
    )
    db.commit()
    db.refresh(target)
    return target
