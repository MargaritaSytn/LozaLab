"""Shared FastAPI dependencies: database session, current user, locale, paging."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AuthError, ForbiddenError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User
from app.repositories.entities import UserRepository
from app.services.storage import FileStorage, LocalFileStorage

bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token from /auth/login")

DbSession = Annotated[Session, Depends(get_db)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_current_user(credentials: BearerCredentials, db: DbSession) -> User:
    """Resolve the user from the ``Authorization: Bearer <token>`` header."""
    if credentials is None:
        raise AuthError("not_authenticated")
    user = UserRepository(db).get(decode_access_token(credentials.credentials))
    if user is None or not user.is_active:
        raise AuthError("token_invalid")
    return user


def get_admin_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Allow only system administrators (administration functions, IR-15 – IR-19)."""
    if not user.is_system_admin:
        raise ForbiddenError("admin_required")
    return user


def get_locale(request: Request) -> str:
    """Locale negotiated by the middleware from ``Accept-Language``."""
    return getattr(request.state, "locale", get_settings().default_locale)


def get_storage() -> FileStorage:
    return LocalFileStorage(get_settings().media_root)


@dataclass(frozen=True)
class Paging:
    limit: int
    offset: int


def get_paging(
    limit: Annotated[int, Query(ge=1, le=500, description="Page size")] = 50,
    offset: Annotated[int, Query(ge=0, description="Number of records to skip")] = 0,
) -> Paging:
    return Paging(limit=limit, offset=offset)


def set_total(response: Response, total: int) -> None:
    """Expose the total number of records for client-side paging."""
    response.headers["X-Total-Count"] = str(total)


CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(get_admin_user)]
RequestLocale = Annotated[str, Depends(get_locale)]
Page = Annotated[Paging, Depends(get_paging)]
Storage = Annotated[FileStorage, Depends(get_storage)]
