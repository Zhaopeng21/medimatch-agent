"""User account API endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from medimatch.api.dependencies import get_current_user
from medimatch.api.rate_limit import enforce_rate_limit, request_source
from medimatch.core.config import (
    LOGIN_RATE_LIMIT_REQUESTS,
    LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    REGISTER_RATE_LIMIT_REQUESTS,
    REGISTER_RATE_LIMIT_WINDOW_SECONDS,
)
from medimatch.core.security import create_access_token
from medimatch.database.models.user import User
from medimatch.database.session import get_db
from medimatch.schemas.user import (
    TokenResponse,
    UserAccountDeactivate,
    UserCreate,
    UserLogin,
    UserPasswordChange,
    UserProfileUpdate,
    UserResponse,
)
from medimatch.services.user_service import (
    EmailAlreadyRegisteredError,
    InvalidCurrentPasswordError,
    PasswordReuseError,
    authenticate_user,
    change_password,
    deactivate_account,
    register_user,
    update_profile,
)
from medimatch.services.rate_limiter import RateLimiter, get_rate_limiter


router = APIRouter(
    prefix="/users",
    tags=["users"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user_account(
    payload: UserCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> UserResponse:
    enforce_rate_limit(
        limiter,
        scope="register",
        identifier=request_source(request),
        limit=REGISTER_RATE_LIMIT_REQUESTS,
        window_seconds=REGISTER_RATE_LIMIT_WINDOW_SECONDS,
    )
    try:
        user = register_user(db, payload)
    except EmailAlreadyRegisteredError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        ) from error

    return UserResponse.model_validate(user)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLogin,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> TokenResponse:
    enforce_rate_limit(
        limiter,
        scope="login",
        identifier=request_source(request),
        limit=LOGIN_RATE_LIMIT_REQUESTS,
        window_seconds=LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )
    user = authenticate_user(db, str(payload.email), payload.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    access_token, expires_in = create_access_token(user.id)
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
    )


@router.get("/me", response_model=UserResponse)
def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse)
def update_current_user(
    payload: UserProfileUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    return UserResponse.model_validate(update_profile(db, current_user, payload))


@router.put("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def update_current_user_password(
    payload: UserPasswordChange,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    try:
        change_password(
            db,
            current_user,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
    except InvalidCurrentPasswordError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The current password is incorrect.",
        ) from error
    except PasswordReuseError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The new password must be different from the current password.",
        ) from error


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_current_user(
    payload: UserAccountDeactivate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    try:
        deactivate_account(db, current_user, password=payload.password)
    except InvalidCurrentPasswordError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The password is incorrect.",
        ) from error
