"""Redis implementation of temporary, owner-scoped AI conversations."""

import json
from hashlib import sha256
import logging
from threading import BoundedSemaphore
from typing import Callable
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage
from redis import Redis
from redis.exceptions import LockError, RedisError

from medimatch.ai.schemas import PatientContext
from medimatch.schemas.chat import ChatResponse
from medimatch.services.chat_service import (
    ChatError,
    ChatService,
    WELCOME_MESSAGE,
    _Conversation,
    invoke_workflow,
)


logger = logging.getLogger(__name__)


class RedisChatService(ChatService):
    """Share short-lived conversations and locks across FastAPI workers."""

    def __init__(
        self,
        *,
        client: Redis,
        key_prefix: str,
        runner: Callable[[dict], dict] = invoke_workflow,
        ttl_seconds: int = 1800,
        max_sessions: int = 100,
        max_user_sessions: int = 5,
        max_turns: int = 20,
        max_concurrent: int = 4,
        idempotency_ttl_seconds: int = 300,
    ):
        self._client = client
        self._key_prefix = key_prefix
        self._runner = runner
        self._ttl = ttl_seconds
        self._max_sessions = max_sessions
        self._max_user_sessions = max_user_sessions
        self._max_turns = max_turns
        self._slots = BoundedSemaphore(max_concurrent)
        self._idempotency_ttl = idempotency_ttl_seconds

    def _session_key(self, session_id: str) -> str:
        return f"{self._key_prefix}:chat:session:{session_id}"

    def _owner_key(self, owner_id: str) -> str:
        return f"{self._key_prefix}:chat:owner:{owner_id}"

    @property
    def _all_sessions_key(self) -> str:
        return f"{self._key_prefix}:chat:sessions"

    def _idempotency_key(self, owner_id: str, message_id: str) -> str:
        digest = sha256(f"{owner_id}:{message_id}".encode("utf-8")).hexdigest()
        return f"{self._key_prefix}:chat:idempotency:{digest}"

    def _claim_idempotency(
        self,
        owner_id: str,
        message_id: str | None,
        message: str,
    ) -> ChatResponse | None:
        if message_id is None:
            return None
        key = self._idempotency_key(owner_id, message_id)
        fingerprint = self._message_fingerprint(message)
        processing = json.dumps(
            {"state": "processing", "fingerprint": fingerprint},
            separators=(",", ":"),
        )
        if self._client.set(key, processing, ex=self._idempotency_ttl, nx=True):
            return None
        raw = self._client.get(key)
        if raw is None:
            if self._client.set(key, processing, ex=self._idempotency_ttl, nx=True):
                return None
            raise ChatError(409, "This message is already being processed. Please wait before retrying.")
        try:
            record = json.loads(raw)
            if record.get("fingerprint") != fingerprint:
                raise ChatError(409, "This message ID was already used for different content.")
            if record.get("state") == "completed":
                return ChatResponse.model_validate(record["response"])
        except ChatError:
            raise
        except (KeyError, TypeError, ValueError):
            logger.warning("Invalid Redis idempotency state rejected")
            raise ChatError(503, "Temporary conversation storage is unavailable. Please try again.") from None
        raise ChatError(409, "This message is already being processed. Please wait before retrying.")

    def _complete_idempotency(
        self,
        owner_id: str,
        message_id: str | None,
        message: str,
        response: ChatResponse,
    ) -> None:
        if message_id is None:
            return
        record = json.dumps(
            {
                "state": "completed",
                "fingerprint": self._message_fingerprint(message),
                "response": response.model_dump(mode="json"),
            },
            separators=(",", ":"),
        )
        self._client.set(
            self._idempotency_key(owner_id, message_id),
            record,
            ex=self._idempotency_ttl,
        )

    def _abandon_idempotency(self, owner_id: str, message_id: str | None) -> None:
        if message_id is not None:
            self._client.delete(self._idempotency_key(owner_id, message_id))

    def _serialize(self, session: _Conversation) -> str:
        messages = []
        for message in session.messages:
            if isinstance(message, HumanMessage):
                role = "user"
            elif isinstance(message, AIMessage):
                role = "assistant"
            else:
                raise ValueError("Unsupported stored message type")
            if not isinstance(message.content, str):
                raise ValueError("Stored message content must be text")
            messages.append({"role": role, "content": message.content})
        return json.dumps(
            {
                "owner_id": session.owner_id,
                "messages": messages,
                "patient_context": session.patient_context.model_dump(mode="json"),
                "turns": session.turns,
            },
            separators=(",", ":"),
        )

    def _deserialize(self, raw: str) -> _Conversation:
        payload = json.loads(raw)
        messages = []
        for item in payload["messages"]:
            role = item["role"]
            content = item["content"]
            if not isinstance(content, str):
                raise ValueError("Stored message content must be text")
            if role == "user":
                messages.append(HumanMessage(content=content))
            elif role == "assistant":
                messages.append(AIMessage(content=content))
            else:
                raise ValueError("Unsupported stored message role")
        return _Conversation(
            owner_id=payload["owner_id"],
            expires_at=0,
            messages=messages,
            patient_context=PatientContext.model_validate(payload["patient_context"]),
            turns=int(payload["turns"]),
        )

    def _clean_session_set(self, key: str) -> set[str]:
        session_ids = set(self._client.smembers(key))
        stale = [session_id for session_id in session_ids if not self._client.exists(self._session_key(session_id))]
        if stale:
            self._client.srem(key, *stale)
            session_ids.difference_update(stale)
        return session_ids

    def _create(self, owner_id: str) -> tuple[str, _Conversation]:
        creation_lock = self._client.lock(
            f"{self._key_prefix}:chat:create-lock",
            timeout=10,
            blocking_timeout=2,
        )
        try:
            if not creation_lock.acquire():
                raise ChatError(429, "Conversation creation is busy. Please try again shortly.")
            owner_sessions = self._clean_session_set(self._owner_key(owner_id))
            all_sessions = self._clean_session_set(self._all_sessions_key)
            if len(owner_sessions) >= self._max_user_sessions or len(all_sessions) >= self._max_sessions:
                raise ChatError(429, "Too many active conversations. Clear an existing conversation or try later.")

            session_id = str(uuid4())
            session = _Conversation(owner_id=owner_id, expires_at=0)
            created = self._client.set(
                self._session_key(session_id),
                self._serialize(session),
                ex=self._ttl,
                nx=True,
            )
            if not created:
                raise ChatError(503, "Temporary conversation storage is unavailable. Please try again.")
            pipeline = self._client.pipeline(transaction=True)
            pipeline.sadd(self._owner_key(owner_id), session_id)
            pipeline.expire(self._owner_key(owner_id), self._ttl * 2)
            pipeline.sadd(self._all_sessions_key, session_id)
            pipeline.expire(self._all_sessions_key, self._ttl * 2)
            pipeline.execute()
            return session_id, session
        finally:
            if creation_lock.owned():
                creation_lock.release()

    def _load(self, owner_id: str, session_id: str) -> _Conversation:
        raw = self._client.get(self._session_key(session_id))
        if raw is None:
            raise ChatError(404, "Conversation not found or expired. Start a new conversation.")
        try:
            session = self._deserialize(raw)
        except (KeyError, TypeError, ValueError):
            logger.warning("Invalid Redis conversation state rejected")
            raise ChatError(
                503,
                "Temporary conversation storage is unavailable. Please try again.",
            ) from None
        if session.owner_id != owner_id:
            raise ChatError(404, "Conversation not found or expired. Start a new conversation.")
        return session

    def purge_expired(self) -> None:
        # Redis removes session keys through native TTL; membership sets are lazily cleaned.
        return None

    def clear_all(self) -> None:
        # Never clear shared conversations when one worker shuts down.
        return None

    def delete(self, owner_id: str, session_id: str) -> None:
        try:
            self._load(owner_id, session_id)
            pipeline = self._client.pipeline(transaction=True)
            pipeline.delete(self._session_key(session_id))
            pipeline.srem(self._owner_key(owner_id), session_id)
            pipeline.srem(self._all_sessions_key, session_id)
            pipeline.execute()
        except ChatError:
            raise
        except RedisError:
            raise ChatError(503, "Temporary conversation storage is unavailable. Please try again.") from None

    def send(
        self,
        owner_id: str,
        message: str,
        session_id: str | None,
        *,
        message_id: str | None = None,
    ) -> ChatResponse:
        try:
            cached_response = self._claim_idempotency(owner_id, message_id, message)
        except RedisError:
            raise ChatError(503, "Temporary conversation storage is unavailable. Please try again.") from None
        if cached_response is not None:
            return cached_response
        if not self._slots.acquire(blocking=False):
            try:
                self._abandon_idempotency(owner_id, message_id)
            except RedisError:
                pass
            raise ChatError(429, "The AI service is busy. Please try again shortly.")
        is_new = session_id is None
        lock = None
        try:
            if is_new:
                session_id, session = self._create(owner_id)
            else:
                assert session_id is not None
                session = None
            lock = self._client.lock(
                f"{self._key_prefix}:chat:lock:{session_id}",
                timeout=240,
                blocking=False,
            )
            if not lock.acquire(blocking=False):
                raise ChatError(409, "A reply is still being prepared. Please wait before sending again.")
            if not is_new:
                session = self._load(owner_id, session_id)
            assert session is not None
            if session.turns >= self._max_turns:
                raise ChatError(409, "This conversation has reached its turn limit. Start a new conversation.")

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
            except Exception:
                logger.warning("AI adapter request failed")
                raise ChatError(503, "The AI service could not respond. Please try again. If symptoms are urgent, seek help now; call 111 in New Zealand.") from None

            session.messages = [*messages, AIMessage(content=reply)]
            session.patient_context = patient_context
            session.turns += 1
            saved = self._client.set(
                self._session_key(session_id),
                self._serialize(session),
                ex=self._ttl,
                xx=True,
            )
            if not saved:
                raise ChatError(409, "This conversation was cleared. Start a new conversation.")
            self._client.expire(self._owner_key(owner_id), self._ttl * 2)
            self._client.expire(self._all_sessions_key, self._ttl * 2)
            self._complete_idempotency(owner_id, message_id, message, response)
            return response
        except (RedisError, LockError):
            try:
                self._abandon_idempotency(owner_id, message_id)
            except RedisError:
                pass
            if is_new and session_id:
                try:
                    self._client.delete(self._session_key(session_id))
                except RedisError:
                    pass
            raise ChatError(503, "Temporary conversation storage is unavailable. Please try again.") from None
        except Exception:
            try:
                self._abandon_idempotency(owner_id, message_id)
            except RedisError:
                pass
            if is_new and session_id:
                try:
                    self._client.delete(self._session_key(session_id))
                    self._client.srem(self._owner_key(owner_id), session_id)
                    self._client.srem(self._all_sessions_key, session_id)
                except RedisError:
                    pass
            raise
        finally:
            if lock is not None:
                try:
                    if lock.owned():
                        lock.release()
                except (RedisError, LockError):
                    logger.warning("Redis conversation lock release failed")
            self._slots.release()
