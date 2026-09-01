"""Traditional back-office endpoints; RAG management is intentionally excluded."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from medimatch.api.dependencies import get_current_admin
from medimatch.database.models.user import User
from medimatch.database.repositories.admin_repository import (
    count_feedback_by_status,
    count_users,
    get_feedback_with_submitter,
    list_audit_logs,
    list_feedback,
    list_users,
)
from medimatch.database.session import get_db
from medimatch.schemas.admin import (
    AdminAuditLogResponse,
    AdminDashboardResponse,
    AdminFeedbackListResponse,
    AdminFeedbackRemoval,
    AdminFeedbackResponse,
    AdminFeedbackSubmitterResponse,
    AdminFeedbackUpdate,
    AdminUserListResponse,
    AdminUserStatusUpdate,
)
from medimatch.schemas.user import UserResponse
from medimatch.services.admin_service import (
    AdminFeedbackNotFoundError,
    AdminFeedbackResponseRequiredError,
    AdminFeedbackTransitionError,
    AdminSelfModificationError,
    AdminTargetNotFoundError,
    process_feedback,
    remove_feedback,
    update_user_active_status,
)
from medimatch.schemas.feedback import FeedbackCategory, FeedbackStatus
from medimatch.services.medicine_catalog_service import load_medicine_catalogue


router = APIRouter(prefix="/admin", tags=["admin"])


def _feedback_response(feedback, submitter: User) -> AdminFeedbackResponse:
    return AdminFeedbackResponse(
        id=feedback.id,
        category=feedback.category,
        message=feedback.message,
        status=feedback.status,
        admin_response=feedback.admin_response,
        handled_by_user_id=feedback.handled_by_user_id,
        resolved_at=feedback.resolved_at,
        created_at=feedback.created_at,
        updated_at=feedback.updated_at,
        submitter=AdminFeedbackSubmitterResponse(
            id=submitter.id,
            email=submitter.email,
            display_name=submitter.display_name,
        ),
    )


@router.get("/dashboard", response_model=AdminDashboardResponse)
def admin_dashboard(
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> AdminDashboardResponse:
    del admin
    total, active, inactive, admins = count_users(db)
    pending, in_progress, resolved = count_feedback_by_status(db)
    return AdminDashboardResponse(
        total_users=total,
        active_users=active,
        inactive_users=inactive,
        admin_users=admins,
        published_medicine_records=len(load_medicine_catalogue()),
        pending_feedback=pending,
        in_progress_feedback=in_progress,
        resolved_feedback=resolved,
    )


@router.get("/users", response_model=AdminUserListResponse)
def admin_users(
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AdminUserListResponse:
    del admin
    users, total = list_users(db, query=q, offset=offset, limit=limit)
    return AdminUserListResponse(
        items=[UserResponse.model_validate(user) for user in users],
        total=total,
        offset=offset,
        limit=limit,
        query=q.strip() if q and q.strip() else None,
    )


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_admin_user(
    user_id: UUID,
    payload: AdminUserStatusUpdate,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    try:
        user = update_user_active_status(
            db,
            actor=admin,
            target_user_id=user_id,
            is_active=payload.is_active,
        )
    except AdminTargetNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User was not found.",
        ) from error
    except AdminSelfModificationError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Administrators cannot change their own active status.",
        ) from error
    return UserResponse.model_validate(user)


@router.get("/audit-logs", response_model=list[AdminAuditLogResponse])
def admin_audit_logs(
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[AdminAuditLogResponse]:
    del admin
    return [
        AdminAuditLogResponse.model_validate(log)
        for log in list_audit_logs(db, limit=limit)
    ]


@router.get("/feedback", response_model=AdminFeedbackListResponse)
def admin_feedback_list(
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    feedback_status: Annotated[FeedbackStatus | None, Query(alias="status")] = None,
    category: Annotated[FeedbackCategory | None, Query()] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AdminFeedbackListResponse:
    del admin
    rows, total = list_feedback(
        db,
        query=q,
        feedback_status=feedback_status,
        category=category,
        offset=offset,
        limit=limit,
    )
    return AdminFeedbackListResponse(
        items=[_feedback_response(feedback, submitter) for feedback, submitter in rows],
        total=total,
        offset=offset,
        limit=limit,
        query=q.strip() if q and q.strip() else None,
        status=feedback_status,
        category=category,
    )


@router.get("/feedback/{feedback_id}", response_model=AdminFeedbackResponse)
def admin_feedback_detail(
    feedback_id: UUID,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> AdminFeedbackResponse:
    del admin
    row = get_feedback_with_submitter(db, feedback_id=feedback_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Feedback was not found.",
        )
    return _feedback_response(*row)


@router.patch("/feedback/{feedback_id}", response_model=AdminFeedbackResponse)
def update_admin_feedback(
    feedback_id: UUID,
    payload: AdminFeedbackUpdate,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> AdminFeedbackResponse:
    try:
        process_feedback(
            db,
            actor=admin,
            feedback_id=feedback_id,
            payload=payload,
        )
    except AdminFeedbackNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Feedback was not found.",
        ) from error
    except AdminFeedbackTransitionError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The requested feedback status transition is not allowed.",
        ) from error
    except AdminFeedbackResponseRequiredError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A response of at least 10 characters is required to resolve feedback.",
        ) from error

    row = get_feedback_with_submitter(db, feedback_id=feedback_id)
    if row is None:  # Defensive: the feedback existed when it was processed.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return _feedback_response(*row)


@router.delete("/feedback/{feedback_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_admin_feedback(
    feedback_id: UUID,
    payload: AdminFeedbackRemoval,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    try:
        remove_feedback(
            db,
            actor=admin,
            feedback_id=feedback_id,
            reason=payload.reason,
        )
    except AdminFeedbackNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Feedback was not found.",
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
