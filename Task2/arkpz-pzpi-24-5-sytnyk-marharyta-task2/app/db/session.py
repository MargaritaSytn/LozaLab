"""Database engine and session management."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

# Every connection works in UTC, so timestamps never depend on the server's local time zone.
engine = create_engine(
    get_settings().database_url, pool_pre_ping=True, connect_args={"options": "-c timezone=utc"}
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request.

    Services commit explicitly when a use case finishes successfully, so the
    response is sent only after the data is durable. Any exception rolls the
    transaction back, so a failed request never leaves partially written data.
    """
    session = SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
