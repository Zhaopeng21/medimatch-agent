"""Business rules for ordinary back-office administration."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from medimatch.database.models.admin_audit_log import AdminAuditLog
from medimatch.database.models.feedback import Feedback
from medimatch.database.models.user import User
from medimatch.schemas.admin import AdminFeedbackUpdate


class AdminTargetNotFoundError(Exception):
    pass


class AdminSelfModificationError(Exception):
    pass


class AdminFeedbackNotFoundError(Exception):
    pass


class AdminFeedbackTransitionError(Exception):
    pass


class AdminFeedbackResponseRequiredError(Exception):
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


def process_feedback(
    db: Session,
    *,
    actor: User,
    feedback_id: UUID,
    payload: AdminFeedbackUpdate,
) -> Feedback:
    feedback = db.get(Feedback, feedback_id)
    if feedback is None:
        raise AdminFeedbackNotFoundError

    allowed_transitions = {
        "pending": {"in_progress"},
        "in_progress": {"pending", "resolved"},
        "resolved": {"in_progress"},
    }
    previous_status = feedback.status
    if (
        payload.status != previous_status
        and payload.status not in allowed_transitions[previous_status]
    ):
        raise AdminFeedbackTransitionError

    response = payload.admin_response.strip() if payload.admin_response else None
    if payload.status == "resolved" and (response is None or len(response) < 10):
        raise AdminFeedbackResponseRequiredError

    feedback.status = payload.status
    feedback.admin_response = response
    feedback.handled_by_user_id = actor.id
    feedback.resolved_at = (
        datetime.now(timezone.utc) if payload.status == "resolved" else None
    )
    db.add(
        AdminAuditLog(
            actor_user_id=actor.id,
            target_user_id=feedback.user_id,
            action=(
                "feedback.status_changed"
                if previous_status != payload.status
                else "feedback.response_updated"
            ),
            details={
                "feedback_id": str(feedback.id),
                "previous_status": previous_status,
                "new_status": payload.status,
                "category": feedback.category,
                "admin_response_present": response is not None,
            },
        )
    )
    db.commit()
    db.refresh(feedback)
    return feedback


def remove_feedback(
    db: Session,
    *,
    actor: User,
    feedback_id: UUID,
    reason: str,
) -> None:
    feedback = db.get(Feedback, feedback_id)
    if feedback is None:
        raise AdminFeedbackNotFoundError
    normalized_reason = reason.strip()
    if len(normalized_reason) < 10:
        raise ValueError("Moderation reason must contain at least 10 characters.")

    db.add(
        AdminAuditLog(
            actor_user_id=actor.id,
            target_user_id=feedback.user_id,
            action="feedback.removed",
            details={
                "feedback_id": str(feedback.id),
                "category": feedback.category,
                "previous_status": feedback.status,
                "moderation_reason": normalized_reason,
            },
        )
    )
    db.delete(feedback)
    db.commit()
