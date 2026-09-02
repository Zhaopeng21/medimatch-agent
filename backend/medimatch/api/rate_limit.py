"""Translate rate-limit service results into safe HTTP responses."""

from fastapi import HTTPException, status

from medimatch.services.rate_limiter import (
    RateLimitExceededError,
    RateLimiter,
    RateLimiterUnavailableError,
)


def enforce_rate_limit(
    limiter: RateLimiter,
    *,
    scope: str,
    identifier: str,
    limit: int,
    window_seconds: int,
) -> None:
    try:
        limiter.check(
            scope=scope,
            identifier=identifier,
            limit=limit,
            window_seconds=window_seconds,
        )
    except RateLimitExceededError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many requests. Please wait {error.retry_after} seconds and try again.",
            headers={"Retry-After": str(error.retry_after)},
        ) from error
    except RateLimiterUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Request protection is temporarily unavailable. Please try again shortly.",
        ) from error


def request_source(request) -> str:
    """Use the socket peer only; do not trust spoofable forwarding headers by default."""
    return request.client.host if request.client else "unknown"
