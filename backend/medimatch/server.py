from uuid import uuid4

from fastapi import FastAPI, Query
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(
        min_length=1,
        max_length=4000,
        description="The message sent by the user.",
        examples=["I have had a mild headache for two days."],
    )
    session_id: str | None = Field(
        default=None,
        description="Existing session ID. Omit it to start a new session.",
    )


app = FastAPI(
    title="MediMatch API",
    version="0.1.0",
)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/sessions/{session_id}")
def get_session(session_id: str) -> dict[str, str]:
    return {
        "session_id": session_id,
        "message": "This is a temporary test session.",
    }


@app.get("/api/v1/messages")
def list_messages(
    limit: int = Query(default=10, ge=1, le=100),
) -> dict[str, int]:
    return {"limit": limit}


@app.post("/api/v1/chat")
def send_chat_message(payload: ChatRequest) -> dict[str, str]:
    session_id = payload.session_id or str(uuid4())

    return {
        "session_id": session_id,
        "assistant_message": f"Test assistant received: {payload.message}",
    }