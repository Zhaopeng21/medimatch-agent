"""Redis-backed fixed-window rate limiting without sensitive identifiers in keys."""

from hashlib import sha256
from typing import Protocol

from redis import Redis
from redis.exceptions import RedisError

from medimatch.core.config import RATE_LIMIT_ENABLED, REDIS_KEY_PREFIX
from medimatch.core.redis_client import redis_client


class RateLimitExceededError(Exception):
    def __init__(self, retry_after: int):
        super().__init__("Rate limit exceeded")
        self.retry_after = max(1, retry_after)


class RateLimiterUnavailableError(Exception):
    pass


class RateLimiter(Protocol):
    def check(self, *, scope: str, identifier: str, limit: int, window_seconds: int) -> None: ...


class NoopRateLimiter:
    def check(self, *, scope: str, identifier: str, limit: int, window_seconds: int) -> None:
        del scope, identifier, limit, window_seconds


class RedisRateLimiter:
    _SCRIPT = """
    local current = redis.call('INCR', KEYS[1])
    if current == 1 then
        redis.call('EXPIRE', KEYS[1], ARGV[1])
    end
    local ttl = redis.call('TTL', KEYS[1])
    return {current, ttl}
    """

    def __init__(self, client: Redis, *, key_prefix: str = REDIS_KEY_PREFIX):
        self._client = client
        self._key_prefix = key_prefix

    def check(self, *, scope: str, identifier: str, limit: int, window_seconds: int) -> None:
        digest = sha256(identifier.encode("utf-8")).hexdigest()[:32]
        key = f"{self._key_prefix}:rate:{scope}:{digest}"
        try:
            current, ttl = self._client.eval(self._SCRIPT, 1, key, window_seconds)
        except RedisError as error:
            raise RateLimiterUnavailableError from error
        if int(current) > limit:
            raise RateLimitExceededError(int(ttl) if int(ttl) > 0 else window_seconds)


rate_limiter: RateLimiter = (
    RedisRateLimiter(redis_client) if RATE_LIMIT_ENABLED else NoopRateLimiter()
)


def get_rate_limiter() -> RateLimiter:
    return rate_limiter
