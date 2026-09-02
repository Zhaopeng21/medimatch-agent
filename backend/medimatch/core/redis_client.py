"""Shared lazy Redis client; creating it does not open a network connection."""

from redis import Redis

from medimatch.core.config import REDIS_URL


redis_client = Redis.from_url(
    REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=3,
    health_check_interval=30,
)


def get_redis_client() -> Redis:
    return redis_client
