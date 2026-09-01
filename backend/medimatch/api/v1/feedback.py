"""Authenticated endpoints for explicitly submitted user feedback."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from medimatch.api.dependencies import get_current_member
from medimatch.database.models.user import User
from medimatch.database.repositories.feedback_repository import (
    create_feedback,
    get_user_feedback,
    list_user_feedback,
    update_feedback,
)
from medimatch.database.session import get_db
from medimatch.schemas.feedback import (
    FeedbackCreate,
    FeedbackListResponse,
    FeedbackResponse,
    FeedbackUpdate,
)


router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackCreate,
    current_user: Annotated[User, Depends(get_current_member)],
    db: Annotated[Session, Depends(get_db)],
) -> FeedbackResponse:
    message = payload.message.strip()
    if len(message) < 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Feedback must contain at least 10 non-space characters.",
        )
    return FeedbackResponse.model_validate(
        create_feedback(
            db,
            user_id=current_user.id,
            category=payload.category,
            message=message,
        )
    )


@router.get("/me", response_model=FeedbackListResponse)
def read_own_feedback(
    current_user: Annotated[User, Depends(get_current_member)],
    db: Annotated[Session, Depends(get_db)],
) -> FeedbackListResponse:
    items, total = list_user_feedback(db, user_id=current_user.id)
    return FeedbackListResponse(
        items=[FeedbackResponse.model_validate(item) for item in items],
        total=total,
    )


@router.put("/{feedback_id}", response_model=FeedbackResponse)
def update_own_feedback(
    feedback_id: UUID,
    payload: FeedbackUpdate,
    current_user: Annotated[User, Depends(get_current_member)],
    db: Annotated[Session, Depends(get_db)],
) -> FeedbackResponse:
    feedback = get_user_feedback(
        db,
        feedback_id=feedback_id,
        user_id=current_user.id,
    )
    if feedback is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Feedback was not found.",
        )
    if feedback.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Feedback can only be edited while it is pending review.",
        )
    message = payload.message.strip()
    if len(message) < 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Feedback must contain at least 10 non-space characters.",
        )
    return FeedbackResponse.model_validate(
        update_feedback(
            db,
            feedback=feedback,
            category=payload.category,
            message=message,
        )
    )


@router.delete("/{feedback_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_own_feedback(
    feedback_id: UUID,
    current_user: Annotated[User, Depends(get_current_member)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    feedback = get_user_feedback(
        db,
        feedback_id=feedback_id,
        user_id=current_user.id,
    )
    if feedback is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Feedback was not found.",
        )
    db.delete(feedback)
    db.commit()
