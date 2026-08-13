from uuid import uuid4

from fastapi import APIRouter, status

from medimatch.schemas.chat import ChatRequest, ChatResponse


router = APIRouter(
    prefix="/chat",
    tags=["chat"],
)


@router.post(
    "",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
)
def send_chat_message(payload: ChatRequest) -> ChatResponse:
    session_id = payload.session_id or str(uuid4())

    return ChatResponse(
        session_id=session_id,
        assistant_message=f"Test assistant received: {payload.message}",
    )
