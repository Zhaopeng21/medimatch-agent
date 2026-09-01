"""Traditional back-office endpoints; RAG management is intentionally excluded."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from medimatch.api.dependencies import get_current_admin
from medimatch.database.models.user import User
from medimatch.database.repositories.admin_repository import (
    count_users,
    list_audit_logs,
    list_users,
)
from medimatch.database.session import get_db
from medimatch.schemas.admin import (
    AdminAuditLogResponse,
    AdminDashboardResponse,
    AdminUserListResponse,
    AdminUserStatusUpdate,
)
from medimatch.schemas.user import UserResponse
from medimatch.services.admin_service import (
    AdminSelfModificationError,
    AdminTargetNotFoundError,
    update_user_active_status,
)
from medimatch.services.medicine_catalog_service import load_medicine_catalogue


router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/dashboard", response_model=AdminDashboardResponse)
def admin_dashboard(
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> AdminDashboardResponse:
    del admin
    total, active, inactive, admins = count_users(db)
    return AdminDashboardResponse(
        total_users=total,
        active_users=active,
        inactive_users=inactive,
        admin_users=admins,
        published_medicine_records=len(load_medicine_catalogue()),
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
