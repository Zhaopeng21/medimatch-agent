from typing import Annotated, Literal, Optional, Sequence, TypedDict
import operator

from langchain_core.messages import BaseMessage
from pydantic import BaseModel, Field


class TriageDecision(BaseModel):
    status: Literal["INQUIRING", "MINOR", "MODERATE", "URGENT"] = Field(
        description=(
            "The triage routing status. Follow these strict clinical rules:\n"
            "- 'INQUIRING': Select this only when a material triage fact is genuinely missing. Ask only for missing facts.\n"
            "- 'MINOR': Sufficient scenario-specific information supports self-care; three filled fields alone are insufficient.\n"
            "- 'MODERATE': Routine clinical assessment is appropriate, or the user requests a GP.\n"
            "- 'URGENT': Select this if there are red-flag fatal symptoms."
        )
    )
    reply_or_reason: str = Field(
        description="Follow-up questions if INQUIRING."
    )
    retrieval_topic: str = Field(default="", description="A supported English retrieval topic, not a confirmed diagnosis. Empty when more information is needed.")


class ToolRoute(BaseModel):
    """The non-emergency user intent selected after clinical triage."""

    intent: Literal[
        "SYMPTOM_TRIAGE",
        "MEDICINE_INFO",
        "FIND_GP",
        "FIND_URGENT_CARE",
        "GENERAL_MEDICAL",
    ] = Field(description="The tool-routing intent for the current user message.")
    reason: str = Field(
        description="A brief explanation grounded in the current message and patient context."
    )


# ===========================
# Structured Conversation Memory
# ===========================
class PatientContext(BaseModel):
    primary_symptom: Optional[str] = None
    duration: Optional[str] = None
    severity: Optional[str] = None
    location: Optional[str] = None
    red_flags: list[str] = Field(default_factory=list)
    red_flags_assessed: bool = False
    denied_red_flags: list[str] = Field(default_factory=list)
    associated_symptoms: list[str] = Field(default_factory=list)
    relevant_context: list[str] = Field(default_factory=list)


class PatientContextUpdate(BaseModel):
    """Null means unchanged; an explicit empty list clears corrected information."""
    primary_symptom: Optional[str] = None
    duration: Optional[str] = None
    severity: Optional[str] = None
    location: Optional[str] = None
    red_flags: Optional[list[str]] = None
    red_flags_assessed: Optional[bool] = None
    denied_red_flags: Optional[list[str]] = None
    associated_symptoms: Optional[list[str]] = None
    relevant_context: Optional[list[str]] = None


class ProductAnswer(BaseModel):
    candidate_id: str = ""
    product_id: str = ""
    supported: bool = False
    ingredient_quote: str = Field(default="", description="Exact short excerpt from chosen product Ingredients, preserving components and strength.")
    reason: str = ""
    caution: str = ""
    reply: str = Field(default="", description="Explain evidence gaps or ask a necessary follow-up if unsupported.")


class PatientState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], operator.add]

    decision: Optional[TriageDecision]

    # Tool intent selected only after the urgent-triage safety gate.
    tool_route: Optional[ToolRoute]

    # Structured short-term memory
    patient_context: PatientContext
