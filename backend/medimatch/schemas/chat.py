from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

from medimatch.ai.schemas import PatientContext


class ChatRequest(BaseModel):
    message: str = Field(
        min_length=1,
        max_length=4000,
        description="The message sent by the user.",
        examples=["I have had a mild headache for two days."],
    )
    session_id: UUID | None = Field(
        default=None,
        description="Existing session ID. Omit it to start a new session.",
    )
    message_id: UUID = Field(
        default_factory=uuid4,
        description="Stable client message ID used to prevent duplicate Agent calls.",
    )

    @field_validator("message")
    @classmethod
    def reject_blank_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message must not be blank.")
        return value


class ChatResponse(BaseModel):
    session_id: str
    message_id: str | None = None
    assistant_message: str
    triage_status: Literal["INQUIRING", "MINOR", "MODERATE", "URGENT"] | None = None
    tool_intent: Literal["SYMPTOM_TRIAGE", "MEDICINE_INFO", "FIND_GP", "FIND_URGENT_CARE", "GENERAL_MEDICAL"] | None = None
    patient_context: PatientContext
