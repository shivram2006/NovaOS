"""FastAPI dependencies for database sessions, cache, authentication, and CSRF."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.cache.base import CacheBackend
from backend.core.config import Settings
from backend.core.errors import AuthenticationError, AuthorizationError
from backend.database.session import Database
from backend.security.auth import (
    AuthenticatedPrincipal,
    require_role,
    verify_csrf,
    verify_session,
)

SESSION_COOKIE_NAME = "novaos_session"
CSRF_HEADER_NAME = "X-CSRF-Token"

LOCAL_OPERATOR_PRINCIPAL = AuthenticatedPrincipal(
    user_id="local-operator",
    username="local-operator",
    role="owner",
    csrf_token="local-no-auth",  # noqa: S106 - local loopback sentinel, never used in prod
    session_id="local-no-auth",
)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings  # type: ignore[no-any-return]


def get_cache(request: Request) -> CacheBackend:
    return request.app.state.cache  # type: ignore[no-any-return]


def get_database(request: Request) -> Database:
    return request.app.state.db  # type: ignore[no-any-return]


def get_db_session(request: Request) -> Generator[Session, None, None]:
    db: Database = request.app.state.db
    with db.session() as session:
        yield session


def get_current_principal(
    request: Request,
    db: Session = Depends(get_db_session),
) -> AuthenticatedPrincipal:
    cfg: Settings = request.app.state.settings
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        try:
            return verify_session(db, token)
        except AuthenticationError as exc:
            if cfg.auth_required:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
                ) from exc
    if not cfg.auth_required:
        return LOCAL_OPERATOR_PRINCIPAL
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required."
    )


def require_owner_csrf(
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> AuthenticatedPrincipal:
    try:
        require_role(principal, {"owner"})
        if (
            principal.session_id != "local-no-auth"
            and request.method not in {"GET", "HEAD", "OPTIONS"}
        ):
            verify_csrf(principal, request.headers.get(CSRF_HEADER_NAME))
    except AuthorizationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return principal
