"""Password hashing and JWT helpers used by authentication services."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from medimatch.core.config import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    JWT_ALGORITHM,
    JWT_SECRET_KEY,
)


password_hash = PasswordHash.recommended()


class InvalidAccessTokenError(Exception):
    """Raised when an access token cannot be trusted."""


def hash_password(password: str) -> str:
    """Create a one-way Argon2 hash for database storage."""
    return password_hash.hash(password)


def verify_password(password: str, password_digest: str) -> bool:
    """Check a plain password against its stored hash."""
    return password_hash.verify(password, password_digest)


def _get_jwt_secret() -> str:
    if not JWT_SECRET_KEY:
        raise RuntimeError(
            "JWT_SECRET_KEY is not configured. Set it before using authentication."
        )
    if len(JWT_SECRET_KEY) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters.")
    return JWT_SECRET_KEY


def create_access_token(user_id: UUID) -> tuple[str, int]:
    """Sign a short-lived access token and return its lifetime in seconds."""
    if ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
        raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be greater than zero.")

    now = datetime.now(UTC)
    lifetime = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": now,
        "exp": now + lifetime,
    }
    token = jwt.encode(
        payload,
        _get_jwt_secret(),
        algorithm=JWT_ALGORITHM,
    )
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> UUID:
    """Verify an access token and return its user ID."""
    try:
        payload = jwt.decode(
            token,
            _get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "type", "iat", "exp"]},
        )
    except jwt.PyJWTError as error:
        raise InvalidAccessTokenError from error

    subject = payload.get("sub")
    if payload.get("type") != "access" or not isinstance(subject, str):
        raise InvalidAccessTokenError

    try:
        return UUID(subject)
    except ValueError as error:
        raise InvalidAccessTokenError from error
