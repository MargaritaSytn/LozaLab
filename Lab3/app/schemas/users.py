"""Schemas for authentication and user profiles."""

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import Locale, UnitSystem
from app.schemas.common import ORMModel, TimeZoneName


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    locale: Locale = Locale.UK
    timezone: TimeZoneName = "Europe/Kyiv"
    unit_system: UnitSystem = UnitSystem.METRIC
    consent: bool = Field(description="Consent to personal data processing (GDPR); must be true")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Access token lifetime, seconds")


class UserRead(ORMModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    locale: Locale
    timezone: str
    unit_system: UnitSystem
    is_system_admin: bool
    consent_given_at: datetime | None
    created_at: datetime


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    locale: Locale | None = None
    timezone: TimeZoneName | None = None
    unit_system: UnitSystem | None = None


class NotificationRead(BaseModel):
    """A notification with its text in the language of the request."""

    id: int
    farm_id: uuid.UUID
    task_id: int | None
    code: str
    message: str
    created_at: datetime
    read_at: datetime | None
