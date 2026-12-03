"""Authentication and user profile endpoints."""

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import ERROR_RESPONSES
from app.schemas.users import (
    LoginRequest,
    PasswordChange,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserRead,
    UserUpdate,
)
from app.services.auth_service import AuthService

router = APIRouter(tags=["auth"], responses=ERROR_RESPONSES)


@router.post(
    "/auth/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user (consent to data processing is required)",
)
def register(data: RegisterRequest, db: DbSession) -> UserRead:
    return UserRead.model_validate(AuthService(db).register(data))


@router.post(
    "/auth/login", response_model=TokenPair, summary="Log in and get access and refresh tokens"
)
def login(data: LoginRequest, db: DbSession) -> TokenPair:
    return AuthService(db).login(data)


@router.post(
    "/auth/refresh",
    response_model=TokenPair,
    summary="Exchange a refresh token for a new token pair",
)
def refresh(data: RefreshRequest, db: DbSession) -> TokenPair:
    return AuthService(db).refresh(data.refresh_token)


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke all refresh tokens of the user",
)
def logout(user: CurrentUser, db: DbSession) -> None:
    AuthService(db).logout(user)


@router.post(
    "/auth/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change the password and revoke all refresh tokens of the user",
)
def change_password(data: PasswordChange, user: CurrentUser, db: DbSession) -> None:
    AuthService(db).change_password(user, data)


@router.get("/users/me", response_model=UserRead, tags=["users"], summary="Current user profile")
def read_me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.patch(
    "/users/me",
    response_model=UserRead,
    tags=["users"],
    summary="Update name, language, time zone or unit system",
)
def update_me(data: UserUpdate, user: CurrentUser, db: DbSession) -> UserRead:
    return UserRead.model_validate(AuthService(db).update_profile(user, data))
