"""Privacy-safe request correlation and structured application logging."""

from contextvars import ContextVar, Token
from datetime import UTC, datetime
from functools import wraps
import json
import logging
from time import perf_counter
from typing import Any, Callable, TypeVar


_request_id: ContextVar[str] = ContextVar("medimatch_request_id", default="-")
_configured = False
F = TypeVar("F", bound=Callable[..., Any])


def get_request_id() -> str:
    return _request_id.get()


def set_request_id(value: str) -> Token[str]:
    return _request_id.set(value)


def reset_request_id(token: Token[str]) -> None:
    _request_id.reset(token)


class JsonLogFormatter(logging.Formatter):
    """Emit one compact JSON object without arbitrary exception text."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            "request_id": get_request_id(),
        }
        fields = getattr(record, "event_fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


def configure_observability(level: str = "INFO") -> None:
    global _configured
    if _configured:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    application_logger = logging.getLogger("medimatch")
    application_logger.handlers.clear()
    application_logger.addHandler(handler)
    application_logger.setLevel(level.upper())
    application_logger.propagate = False
    _configured = True


def log_event(logger: logging.Logger, level: int, event: str, **fields: Any) -> None:
    logger.log(level, event, extra={"event_fields": fields})


def observe_stage(stage: str) -> Callable[[F], F]:
    """Time one Agent stage without logging state, prompts, or message content."""

    def decorate(function: F) -> F:
        @wraps(function)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            started = perf_counter()
            try:
                result = function(*args, **kwargs)
            except Exception as error:
                log_event(
                    logging.getLogger(function.__module__),
                    logging.WARNING,
                    "agent_stage_failed",
                    stage=stage,
                    error_type=type(error).__name__,
                    duration_ms=round((perf_counter() - started) * 1000, 2),
                )
                raise
            log_event(
                logging.getLogger(function.__module__),
                logging.INFO,
                "agent_stage_completed",
                stage=stage,
                duration_ms=round((perf_counter() - started) * 1000, 2),
            )
            return result

        return wrapped  # type: ignore[return-value]

    return decorate
