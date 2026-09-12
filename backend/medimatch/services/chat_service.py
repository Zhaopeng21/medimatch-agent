"""Bridge to the unchanged LangGraph engine with temporary conversation state.

The local fallback uses process memory; Docker uses Redis across workers. Neither
mode writes conversations to PostgreSQL, files, or LangSmith traces.
"""

from dataclasses import dataclass, field
from hashlib import sha256
import logging
from threading import BoundedSemaphore, Lock, RLock
from time import monotonic
from typing import Callable
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage
from langsmith import tracing_context

from medimatch.ai.schemas import PatientContext
from medimatch.schemas.chat import ChatResponse


logger = logging.getLogger(__name__)
WELCOME_MESSAGE = (
    "Kia ora! I am your intelligent triage assistant. Please describe your symptoms "
    "or tell me what medical assistance you need today."
)


class ChatError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def invoke_workflow(state: dict) -> dict:
    # Lazy loading keeps authentication available while the AI engine loads.
    from medimatch.ai.agent.workflow import triage_workflow

    with tracing_context(enabled=False):
        return triage_workflow.invoke(state)


@dataclass
class _Conversation:
    owner_id: str
    expires_at: float
    messages: list = field(default_factory=lambda: [AIMessage(content=WELCOME_MESSAGE)])
    patient_context: PatientContext = field(default_factory=PatientContext)
    turns: int = 0
    lock: Lock = field(default_factory=Lock)


class ChatService:
    def __init__(
        self,
        *,
        runner: Callable[[dict], dict] = invoke_workflow,
        clock: Callable[[], float] = monotonic,
        ttl_seconds: int = 1800,
        max_sessions: int = 100,
        max_user_sessions: int = 5,
        max_turns: int = 20,
        max_concurrent: int = 4,
        idempotency_ttl_seconds: int = 300,
    ):
        self._runner = runner
        self._clock = clock
        self._ttl = ttl_seconds
        self._max_sessions = max_sessions
        self._max_user_sessions = max_user_sessions
        self._max_turns = max_turns
        self._sessions: dict[str, _Conversation] = {}
        self._lock = RLock()
        self._slots = BoundedSemaphore(max_concurrent)
        self._idempotency_ttl = idempotency_ttl_seconds
        self._idempotency: dict[
            tuple[str, str], tuple[float, str, ChatResponse | None]
        ] = {}

    @staticmethod
    def _message_fingerprint(message: str) -> str:
        return sha256(message.encode("utf-8")).hexdigest()

    def _claim_idempotency(
        self,
        owner_id: str,
        message_id: str | None,
        message: str,
    ) -> ChatResponse | None:
        if message_id is None:
            return None
        now = self._clock()
        key = (owner_id, message_id)
        fingerprint = self._message_fingerprint(message)
        with self._lock:
            expired = [item for item, record in self._idempotency.items() if record[0] <= now]
            for item in expired:
                del self._idempotency[item]
            existing = self._idempotency.get(key)
            if existing is not None:
                _, saved_fingerprint, response = existing
                if saved_fingerprint != fingerprint:
                    raise ChatError(409, "This message ID was already used for different content.")
                if response is None:
                    raise ChatError(409, "This message is already being processed. Please wait before retrying.")
                return response.model_copy(deep=True)
            self._idempotency[key] = (
                now + self._idempotency_ttl,
                fingerprint,
                None,
            )
        return None

    def _complete_idempotency(
        self,
        owner_id: str,
        message_id: str | None,
        message: str,
        response: ChatResponse,
    ) -> None:
        if message_id is None:
            return
        with self._lock:
            self._idempotency[(owner_id, message_id)] = (
                self._clock() + self._idempotency_ttl,
                self._message_fingerprint(message),
                response.model_copy(deep=True),
            )

    def _abandon_idempotency(self, owner_id: str, message_id: str | None) -> None:
        if message_id is not None:
            with self._lock:
                self._idempotency.pop((owner_id, message_id), None)

    def purge_expired(self) -> None:
        with self._lock:
            now = self._clock()
            expired = [
                key for key, session in self._sessions.items()
                if session.expires_at <= now and not session.lock.locked()
            ]
            for key in expired:
                del self._sessions[key]

    def clear_all(self) -> None:
        with self._lock:
            self._sessions.clear()
            self._idempotency.clear()

    def delete(self, owner_id: str, session_id: str) -> None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.owner_id != owner_id:
                raise ChatError(404, "Conversation not found or expired. Start a new conversation.")
            # In-flight requests cannot put this conversation back into the store.
            del self._sessions[session_id]

    def _acquire(self, owner_id: str, session_id: str | None):
        with self._lock:
            self.purge_expired()
            if session_id is None:
                user_count = sum(s.owner_id == owner_id for s in self._sessions.values())
                if len(self._sessions) >= self._max_sessions or user_count >= self._max_user_sessions:
                    raise ChatError(429, "Too many active conversations. Clear an existing conversation or try later.")
                session_id = str(uuid4())
                session = _Conversation(owner_id=owner_id, expires_at=self._clock() + self._ttl)
                self._sessions[session_id] = session
            else:
                session = self._sessions.get(session_id)
                if session is None or session.owner_id != owner_id:
                    raise ChatError(404, "Conversation not found or expired. Start a new conversation.")
            if not session.lock.acquire(blocking=False):
                raise ChatError(409, "A reply is still being prepared. Please wait before sending again.")
            return session_id, session

    def send(
        self,
        owner_id: str,
        message: str,
        session_id: str | None,
        *,
        message_id: str | None = None,
    ) -> ChatResponse:
        cached_response = self._claim_idempotency(owner_id, message_id, message)
        if cached_response is not None:
            return cached_response
        if not self._slots.acquire(blocking=False):
            self._abandon_idempotency(owner_id, message_id)
            raise ChatError(429, "The AI service is busy. Please try again shortly.")
        session = None
        is_new = session_id is None
        try:
            session_id, session = self._acquire(owner_id, session_id)
            if session.turns >= self._max_turns:
                raise ChatError(409, "This conversation has reached its turn limit. Start a new conversation.")
            # A failed model/tool call must not mutate the previous conversation.
            messages = [item.model_copy(deep=True) for item in session.messages]
            messages.append(HumanMessage(content=message))
            try:
                result = self._runner({
                    "messages": messages,
                    "patient_context": session.patient_context.model_copy(deep=True),
                })
                last_message = result["messages"][-1]
                reply = last_message.content
                if not isinstance(last_message, AIMessage) or not isinstance(reply, str) or not reply.strip() or len(reply) > 20000:
                    raise ValueError("Invalid assistant reply")
                decision = result.get("decision")
                route = result.get("tool_route")
                patient_context = PatientContext.model_validate(result["patient_context"])
                response = ChatResponse(
                    session_id=session_id,
                    message_id=message_id,
                    assistant_message=reply,
                    triage_status=decision.status if decision else None,
                    tool_intent=route.intent if route else None,
                    patient_context=patient_context,
                )
            except Exception as error:
                # Exception strings/tracebacks can expose prompts or credentials.
                logger.warning("AI adapter request failed (%s)", type(error).__name__)
                raise ChatError(503, "The AI service could not respond. Please try again. If symptoms are urgent, seek help now; call 111 in New Zealand.") from None
            with self._lock:
                if self._sessions.get(session_id) is not session:
                    raise ChatError(409, "This conversation was cleared. Start a new conversation.")
                session.messages = [*messages, AIMessage(content=reply)]
                session.patient_context = patient_context
                session.turns += 1
            self._complete_idempotency(owner_id, message_id, message, response)
            return response
        except Exception:
            self._abandon_idempotency(owner_id, message_id)
            if is_new and session is not None:
                with self._lock:
                    self._sessions.pop(session_id, None)
            raise
        finally:
            if session is not None:
                with self._lock:
                    session.expires_at = self._clock() + self._ttl
                    session.lock.release()
            self._slots.release()


def _build_chat_service() -> ChatService:
    from medimatch.core.config import (
        CHAT_IDEMPOTENCY_TTL_SECONDS,
        CHAT_SESSION_BACKEND,
        CHAT_SESSION_TTL_SECONDS,
        REDIS_KEY_PREFIX,
    )

    if CHAT_SESSION_BACKEND == "redis":
        from medimatch.core.redis_client import redis_client
        from medimatch.services.redis_chat_service import RedisChatService

        return RedisChatService(
            client=redis_client,
            key_prefix=REDIS_KEY_PREFIX,
            ttl_seconds=CHAT_SESSION_TTL_SECONDS,
            idempotency_ttl_seconds=CHAT_IDEMPOTENCY_TTL_SECONDS,
        )
    return ChatService(
        ttl_seconds=CHAT_SESSION_TTL_SECONDS,
        idempotency_ttl_seconds=CHAT_IDEMPOTENCY_TTL_SECONDS,
    )


chat_service = _build_chat_service()


def get_chat_service() -> ChatService:
    return chat_service
