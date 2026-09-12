from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status

from medimatch.api.dependencies import get_current_user
from medimatch.api.rate_limit import enforce_rate_limit
from medimatch.core.config import CHAT_RATE_LIMIT_REQUESTS, CHAT_RATE_LIMIT_WINDOW_SECONDS
from medimatch.database.models.user import User
from medimatch.schemas.chat import ChatRequest, ChatResponse
from medimatch.services.chat_service import ChatError, ChatService, get_chat_service
from medimatch.services.rate_limiter import RateLimiter, get_rate_limiter


router = APIRouter(
    prefix="/chat",
    tags=["chat"],
)


@router.post(
    "",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
)
def send_chat_message(
    payload: ChatRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> ChatResponse:
    response.headers["Cache-Control"] = "no-store"
    enforce_rate_limit(
        limiter,
        scope="chat",
        identifier=str(current_user.id),
        limit=CHAT_RATE_LIMIT_REQUESTS,
        window_seconds=CHAT_RATE_LIMIT_WINDOW_SECONDS,
    )
    try:
        return service.send(
            str(current_user.id),
            payload.message,
            str(payload.session_id) if payload.session_id else None,
            message_id=str(payload.message_id),
        )
    except ChatError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from None


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def clear_conversation(
    session_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> Response:
    try:
        service.delete(str(current_user.id), str(session_id))
    except ChatError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from None
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
