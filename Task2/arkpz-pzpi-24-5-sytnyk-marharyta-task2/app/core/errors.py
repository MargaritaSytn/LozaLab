"""Application exceptions and their translation into HTTP responses."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.i18n import translate

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base error with an HTTP status, a stable code and message parameters."""

    status_code: int = status.HTTP_400_BAD_REQUEST

    def __init__(self, code: str, status_code: int | None = None, **params: object) -> None:
        super().__init__(code)
        self.code = code
        self.params = params
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(AppError):
    """Requested entity does not exist or is not visible to the caller."""

    status_code = status.HTTP_404_NOT_FOUND

    def __init__(self, entity: str) -> None:
        super().__init__("not_found", entity=entity)


class ConflictError(AppError):
    """The request conflicts with the current state of data."""

    status_code = status.HTTP_409_CONFLICT


class AuthError(AppError):
    """Missing or invalid credentials."""

    status_code = status.HTTP_401_UNAUTHORIZED


class ForbiddenError(AppError):
    """The caller is authenticated but lacks permissions."""

    status_code = status.HTTP_403_FORBIDDEN

    def __init__(self, code: str = "forbidden", **params: object) -> None:
        super().__init__(code, **params)


def _locale_of(request: Request) -> str:
    return getattr(request.state, "locale", "uk")


def _error_body(code: str, message: str, details: object | None = None) -> dict:
    body: dict = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return body


def register_error_handlers(app: FastAPI) -> None:
    """Attach handlers that convert exceptions into localized JSON errors."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        message = translate(exc.code, _locale_of(request), **exc.params)
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(
            _error_body(exc.code, message), status_code=exc.status_code, headers=headers
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(p) for p in err.get("loc", ())), "issue": err.get("msg", "")}
            for err in exc.errors()
        ]
        message = translate("validation_error", _locale_of(request))
        return JSONResponse(_error_body("validation_error", message, details), status_code=422)

    @app.exception_handler(IntegrityError)
    async def handle_integrity(request: Request, exc: IntegrityError) -> JSONResponse:
        detail = str(exc.orig).splitlines()[0] if exc.orig else "integrity"
        logger.warning("Integrity error: %s", detail)
        message = translate("conflict", _locale_of(request), detail=detail)
        return JSONResponse(_error_body("conflict", message), status_code=409)

    @app.exception_handler(SQLAlchemyError)
    async def handle_db_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.exception("Database error")
        message = translate("database_error", _locale_of(request))
        return JSONResponse(_error_body("database_error", message), status_code=500)
