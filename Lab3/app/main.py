"""Application entry point: creates the FastAPI app and wires all components."""

import logging

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.deps import DbSession
from app.api.v1 import (
    admin,
    analytics,
    auth,
    exchange,
    farms,
    nodes,
    notifications,
    summaries,
    work,
)
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.i18n import negotiate_locale
from app.core.request_context import client_ip
from app.core.security import utc_now

API_DESCRIPTION = """
REST API of the server part of the **Vineyard Condition Monitoring System**
(Програмна система для моніторингу стану виноградників).

* Users authenticate with JWT (`Authorization: Bearer <token>`).
* Sensor nodes authenticate with a device key (`X-Device-Key`).
* Error messages are localized with `Accept-Language: uk` or `en`.
* All timestamps are ISO 8601 in UTC; measurements are stored in metric units.
"""

OPENAPI_TAGS = [
    {"name": "auth", "description": "Registration, login, tokens"},
    {"name": "users", "description": "Profile and preferences (language, time zone, units)"},
    {"name": "farms", "description": "Farms (data isolation unit)"},
    {"name": "members", "description": "Farm members and roles"},
    {"name": "plots", "description": "Vineyard plots with GeoJSON contours"},
    {"name": "nodes", "description": "Sensor node registry"},
    {"name": "device", "description": "Endpoints called by the IoT client"},
    {"name": "measurements", "description": "Raw readings"},
    {"name": "analytics", "description": "Hourly aggregates and agrometeorological indicators"},
    {"name": "rules", "description": "Rules for detecting unusual conditions"},
    {"name": "events", "description": "Detected unusual-condition events"},
    {"name": "inspection-tasks", "description": "Field inspection tasks and their life cycle"},
    {"name": "routes", "description": "Planned field rounds"},
    {"name": "inspections", "description": "Inspection journal"},
    {"name": "photos", "description": "Vine photos"},
    {"name": "summaries", "description": "Condition summaries with references and draft tasks"},
    {"name": "notifications", "description": "In-app notifications about urgent inspections"},
    {"name": "exchange", "description": "Export and import of farm data (JSON, GeoJSON, CSV)"},
    {"name": "admin", "description": "System administration (system administrators only)"},
    {"name": "system", "description": "Service status"},
]


def create_app() -> FastAPI:
    """Build the application: middleware, error handlers and routers."""
    settings = get_settings()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=API_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        openapi_url=f"{settings.api_prefix}/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Total-Count", "Content-Language"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:
        """Negotiate the response language and remember the client address for the audit log."""
        request.state.locale = negotiate_locale(request.headers.get("accept-language"))
        client_ip.set(request.client.host if request.client else None)
        response = await call_next(request)
        response.headers["Content-Language"] = request.state.locale
        return response

    register_error_handlers(app)

    modules = (auth, farms, nodes, analytics, work, summaries, notifications, exchange, admin)
    for module in modules:
        app.include_router(module.router, prefix=settings.api_prefix)

    @app.get(
        f"{settings.api_prefix}/health", tags=["system"], summary="Service and database status"
    )
    def health(db: DbSession) -> dict:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok", "time": utc_now().isoformat()}

    return app


app = create_app()
