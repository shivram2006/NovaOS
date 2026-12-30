"""Authentication routes: first-run setup, login, logout, and session introspection."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.deps import (
    SESSION_COOKIE_NAME,
    get_app_settings,
    get_cache,
    get_current_principal,
    get_db_session,
    require_owner_csrf,
)
from backend.cache.base import CacheBackend
from backend.core.config import Settings
from backend.core.errors import AuthenticationError, RateLimitError
from backend.security.auth import (
    AuthenticatedPrincipal,
    count_users,
    create_user,
    login_user,
    logout_session,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class AuthCredentials(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=8, max_length=256)


class PrincipalResponse(BaseModel):
    user_id: str
    username: str
    role: str
    csrf_token: str


class SetupStatusResponse(BaseModel):
    needs_setup: bool
    auth_required: bool = True


@router.get("/status", response_model=SetupStatusResponse)
def auth_status(
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> SetupStatusResponse:
    return SetupStatusResponse(
        needs_setup=count_users(db) == 0,
        auth_required=settings.auth_required,
    )


@router.post("/setup", response_model=PrincipalResponse, status_code=status.HTTP_201_CREATED)
def setup_owner(
    body: AuthCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db_session),
    cache: CacheBackend = Depends(get_cache),
    settings: Settings = Depends(get_app_settings),
) -> PrincipalResponse:
    """Create the initial owner account only when zero users exist."""
    if count_users(db) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Initial setup already completed.",
        )
    create_user(db, username=body.username, password=body.password, role="owner", actor="setup")
    client_ip = request.client.host if request.client else "127.0.0.1"
    raw_token, principal = login_user(
        db,
        cache,
        username=body.username,
        password=body.password,
        client_ip=client_ip,
        ttl_hours=settings.session_ttl_hours,
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
    )
    return PrincipalResponse(
        user_id=principal.user_id,
        username=principal.username,
        role=principal.role,
        csrf_token=principal.csrf_token,
    )


@router.post("/login", response_model=PrincipalResponse)
def login(
    body: AuthCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db_session),
    cache: CacheBackend = Depends(get_cache),
    settings: Settings = Depends(get_app_settings),
) -> PrincipalResponse:
    client_ip = request.client.host if request.client else "127.0.0.1"
    try:
        raw_token, principal = login_user(
            db,
            cache,
            username=body.username,
            password=body.password,
            client_ip=client_ip,
            ttl_hours=settings.session_ttl_hours,
        )
    except RateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except AuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
    )
    return PrincipalResponse(
        user_id=principal.user_id,
        username=principal.username,
        role=principal.role,
        csrf_token=principal.csrf_token,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db_session),
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
) -> None:
    logout_session(db, request.cookies.get(SESSION_COOKIE_NAME), actor=principal.username)
    response.delete_cookie(SESSION_COOKIE_NAME)


@router.get("/me", response_model=PrincipalResponse)
def me(principal: AuthenticatedPrincipal = Depends(get_current_principal)) -> PrincipalResponse:
    return PrincipalResponse(
        user_id=principal.user_id,
        username=principal.username,
        role=principal.role,
        csrf_token=principal.csrf_token,
    )
