"""Local authentication with Argon2id, sessions, CSRF tokens, and rate limiting (Part G3)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.cache.base import CacheBackend
from backend.core.errors import AuthenticationError, AuthorizationError, RateLimitError
from backend.database.models import AuthSession, User
from backend.database.session import utcnow
from backend.security.audit import record_audit
from backend.security.passwords import hash_password, verify_password

VALID_ROLES = frozenset({"owner", "viewer", "service"})


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: str
    username: str
    role: str
    session_id: str
    csrf_token: str


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def count_users(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(User)) or 0)


def create_user(
    db: Session,
    *,
    username: str,
    password: str,
    role: str = "viewer",
    actor: str = "system",
) -> User:
    normalized = username.strip().lower()
    if not normalized:
        raise ValueError("Username cannot be empty.")
    if role not in VALID_ROLES:
        raise ValueError(f"Invalid role '{role}'. Must be one of {sorted(VALID_ROLES)}.")

    existing = db.scalar(select(User).where(User.username == normalized))
    if existing is not None:
        raise ValueError(f"Username '{normalized}' already exists.")

    user = User(
        username=normalized,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        category="auth",
        action="user_created",
        actor=actor,
        target_type="user",
        target_id=user.id,
        details={"username": normalized, "role": role},
    )
    return user


def login_user(
    db: Session,
    cache: CacheBackend,
    *,
    username: str,
    password: str,
    client_ip: str = "127.0.0.1",
    ttl_hours: int = 24,
    max_attempts: int = 5,
    window_seconds: int = 60,
) -> tuple[str, AuthenticatedPrincipal]:
    """Authenticate user with rate limiting and create a DB-backed session."""
    normalized = username.strip().lower()
    ip_ok = cache.allow_rate_limit(f"login:ip:{client_ip}", max_attempts, window_seconds)
    user_ok = cache.allow_rate_limit(f"login:user:{normalized}", max_attempts, window_seconds)
    if not (ip_ok and user_ok):
        record_audit(
            db,
            category="auth",
            action="login_rate_limited",
            actor=normalized or "unknown",
            details={"client_ip": client_ip},
        )
        raise RateLimitError("Too many login attempts. Please wait and retry.")

    user = db.scalar(select(User).where(User.username == normalized))
    if user is None or not user.is_active or not verify_password(user.password_hash, password):
        record_audit(
            db,
            category="auth",
            action="login_failed",
            actor=normalized or "unknown",
            details={"client_ip": client_ip},
        )
        raise AuthenticationError("Invalid username or password.")

    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_hex(24)
    session = AuthSession(
        user_id=user.id,
        token_hash=_hash_token(raw_token),
        csrf_token=csrf_token,
        expires_at=utcnow() + timedelta(hours=ttl_hours),
        revoked=False,
    )
    db.add(session)
    db.flush()
    record_audit(
        db,
        category="auth",
        action="login_succeeded",
        actor=user.username,
        target_type="session",
        target_id=session.id,
        details={"client_ip": client_ip, "role": user.role},
    )
    return raw_token, AuthenticatedPrincipal(
        user_id=user.id,
        username=user.username,
        role=user.role,
        session_id=session.id,
        csrf_token=csrf_token,
    )


def verify_session(db: Session, raw_token: str | None) -> AuthenticatedPrincipal:
    """Resolve a raw session cookie token to an active principal."""
    if not raw_token:
        raise AuthenticationError("Authentication required.")

    token_hash = _hash_token(raw_token)
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))
    if session is None or session.revoked or session.expires_at <= utcnow():
        raise AuthenticationError("Session expired or invalid.")

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User account inactive.")

    return AuthenticatedPrincipal(
        user_id=user.id,
        username=user.username,
        role=user.role,
        session_id=session.id,
        csrf_token=session.csrf_token,
    )


def verify_csrf(principal: AuthenticatedPrincipal, header_token: str | None) -> None:
    """Verify double-submit CSRF token on mutating requests."""
    if not header_token or not hmac.compare_digest(principal.csrf_token, header_token):
        raise AuthorizationError("Invalid or missing CSRF token.")


def require_role(principal: AuthenticatedPrincipal, allowed_roles: set[str]) -> None:
    if principal.role not in allowed_roles:
        raise AuthorizationError(
            f"Role '{principal.role}' is not allowed. Requires one of {sorted(allowed_roles)}."
        )


def logout_session(db: Session, raw_token: str | None, actor: str = "unknown") -> None:
    if not raw_token:
        return
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == _hash_token(raw_token)))
    if session is not None and not session.revoked:
        session.revoked = True
        db.flush()
        record_audit(
            db,
            category="auth",
            action="logout",
            actor=actor,
            target_type="session",
            target_id=session.id,
        )
