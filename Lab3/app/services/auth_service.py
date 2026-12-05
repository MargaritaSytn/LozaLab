"""Registration, login and token lifecycle."""

from datetime import timedelta
from typing import NoReturn

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, AuthError, ConflictError
from app.core.security import (
    create_access_token,
    generate_secret_token,
    hash_password,
    sha256_hex,
    utc_now,
    verify_password,
)
from app.models import RefreshToken, User
from app.models.enums import AuditAction
from app.repositories.entities import RefreshTokenRepository, UserRepository
from app.schemas.users import (
    LoginRequest,
    PasswordChange,
    RegisterRequest,
    TokenPair,
    UserUpdate,
)
from app.services.audit_service import AuditService


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.tokens = RefreshTokenRepository(db)
        self.audit = AuditService(db)

    def register(self, data: RegisterRequest) -> User:
        """Create an account. Explicit consent to data processing is mandatory (GDPR)."""
        if not data.consent:
            raise AppError("consent_required", status_code=422)
        if self.users.get_by_email(data.email) is not None:
            raise ConflictError("email_taken")
        user = User(
            email=data.email.lower(),
            password_hash=hash_password(data.password),
            full_name=data.full_name.strip(),
            locale=data.locale,
            timezone=data.timezone,
            unit_system=data.unit_system,
            consent_given_at=utc_now(),
        )
        self.users.add(user)
        self.db.commit()
        return user

    def login(self, data: LoginRequest) -> TokenPair:
        user = self.users.get_by_email(data.email)
        # The same error for unknown e-mail and wrong password prevents account enumeration.
        if user is None or not verify_password(data.password, user.password_hash):
            self._reject_login(user, "invalid_credentials")
        if not user.is_active:
            self._reject_login(user, "user_inactive")
        user.last_login_at = utc_now()
        pair = self._issue_tokens(user)
        self.audit.record(AuditAction.LOGIN, user.id, "user", user.id)
        self.db.commit()
        return pair

    def _reject_login(self, user: User | None, code: str) -> NoReturn:
        """Record a failed login (a series of them shows password guessing) and refuse it."""
        self.audit.record(AuditAction.LOGIN_FAILED, user.id if user else None, reason=code)
        self.db.commit()
        raise AuthError(code)

    def refresh(self, refresh_token: str) -> TokenPair:
        """Exchange a valid refresh token for a new pair (the old one is revoked)."""
        stored = self.tokens.get_by_hash(sha256_hex(refresh_token))
        now = utc_now()
        if stored is None or stored.revoked_at is not None or stored.expires_at <= now:
            raise AuthError("token_invalid")
        user = self.users.get(stored.user_id)
        if user is None or not user.is_active:
            raise AuthError("token_invalid")
        stored.revoked_at = now
        pair = self._issue_tokens(user)
        self.db.commit()
        return pair

    def logout(self, user: User) -> None:
        """Revoke all refresh tokens of the user."""
        self.tokens.revoke_all_for_user(user.id, utc_now())
        self.db.commit()

    def change_password(self, user: User, data: PasswordChange) -> None:
        """Replace the password and end all sessions, in case the old one was stolen."""
        if not verify_password(data.current_password, user.password_hash):
            raise AppError("wrong_password", status_code=422)
        user.password_hash = hash_password(data.new_password)
        self.tokens.revoke_all_for_user(user.id, utc_now())
        self.audit.record(AuditAction.PASSWORD_CHANGED, user.id, "user", user.id)
        self.db.commit()

    def update_profile(self, user: User, data: UserUpdate) -> User:
        self.users.update(user, data.model_dump(exclude_unset=True, exclude_none=True))
        self.db.commit()
        return user

    def _issue_tokens(self, user: User) -> TokenPair:
        settings = get_settings()
        access_token, expires_in = create_access_token(user.id)
        refresh_plain = generate_secret_token()
        self.tokens.add(
            RefreshToken(
                user_id=user.id,
                token_hash=sha256_hex(refresh_plain),
                expires_at=utc_now() + timedelta(days=settings.refresh_token_ttl_days),
            )
        )
        return TokenPair(
            access_token=access_token, refresh_token=refresh_plain, expires_in=expires_in
        )
