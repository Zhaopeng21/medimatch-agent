"""Dependencies shared by API endpoints."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from medimatch.core.security import InvalidAccessTokenError, decode_access_token
from medimatch.database.models.user import User
from medimatch.database.repositories.user_repository import get_user_by_id
from medimatch.database.session import get_db


bearer_scheme = HTTPBearer(auto_error=False)


def get_api_version() -> str:
    return "v1"


def _credentials_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Resolve the active user represented by a bearer access token."""
    if credentials is None:
        raise _credentials_error()

    try:
        user_id = decode_access_token(credentials.credentials)
    except InvalidAccessTokenError:
        raise _credentials_error() from None

    user = get_user_by_id(db, user_id)
    if user is None:
        raise _credentials_error()
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )
    return user


def get_current_admin(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Require an authenticated, active administrator."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    return current_user


def get_current_member(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Require an ordinary member account rather than an administrator."""
    if current_user.role != "user":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action is available to ordinary user accounts only.",
        )
    return current_user
