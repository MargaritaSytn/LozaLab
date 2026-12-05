"""Application settings.

All values can be overridden with environment variables prefixed with ``VCMS_``
(for example ``VCMS_DATABASE_URL``) or with a ``.env`` file in the project root.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration of the server part."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="VCMS_", extra="ignore")

    app_name: str = "Vineyard Condition Monitoring System"
    api_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://vcms:vcms@localhost:5432/vcms"

    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_ttl_min: int = 15
    refresh_token_ttl_days: int = 14

    media_root: str = "./media"
    max_photo_size_mb: int = 10
    allowed_photo_types: tuple[str, ...] = ("image/jpeg", "image/png", "image/webp")

    max_batch_size: int = 100
    default_page_size: int = 50
    max_page_size: int = 500

    # How far back the processing job re-evaluates the rules; longer than the
    # longest rule duration (R-02, 24 h) so that such a period is fully visible.
    detection_window_h: int = 48
    processing_interval_min: int = 15  # how often the worker processes all farms

    default_locale: str = "uk"
    supported_locales: tuple[str, ...] = ("uk", "en")


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance (one per process)."""
    return Settings()
