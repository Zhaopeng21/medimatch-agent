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


class ChatResponse(BaseModel):
    session_id: str
    assistant_message: str
