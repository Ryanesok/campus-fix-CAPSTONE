# backend/app/core/auth.py
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import httpx
from sqlalchemy.orm import Session
from supabase import Client, create_client
from supabase_auth.errors import AuthApiError, AuthError, AuthRetryableError

from app.core.config import get_settings
from app.core.session import (
    get_active_session,
    revoke_session,
    touch_session_activity,
    verify_csrf,
)
from app.db.session import get_db
from app.models import Profile, UserRole
from app.services.sso import check_central_session_status

bearer_scheme = HTTPBearer(auto_error=False)

DEV_TOKEN_ROLES: dict[str, UserRole] = {
    "dev-admin-token": UserRole.ADMIN,
    "dev-reporter-token": UserRole.REPORTER,
    "dev-mock-token-admin": UserRole.ADMIN,
    "dev-mock-token-reporter": UserRole.REPORTER,
}


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    role: UserRole
    auth_source: str = "local"
    session_id: UUID | None = None


@lru_cache
def get_supabase_auth_client() -> Client:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise RuntimeError("Supabase Auth belum dikonfigurasi.")
    return create_client(settings.supabase_url, settings.supabase_anon_key)


NON_ACTIVITY_PATHS = {"/api/auth/me", "/api/auth/session"}


def _authenticate_request(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
    *,
    touch_activity: bool = True,
) -> CurrentUser:
    settings = get_settings()
    session_cookie = request.cookies.get(settings.session_cookie_name)

    if session_cookie:
        try:
            session_row = get_active_session(db, session_cookie)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Layanan sesi tidak dapat dijangkau.",
            ) from exc

        if session_row is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesi telah berakhir atau tidak valid.",
            )

        verify_csrf(request, session_row)

        try:
            profile = db.get(Profile, session_row.profile_id)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Layanan profil tidak dapat dijangkau.",
            ) from exc

        if profile is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Profile user belum tersedia.")
        if getattr(profile, "is_active", True) is False or getattr(profile, "status", "active") != "active":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akun Anda tidak aktif.")

        if session_row.auth_source == "mysuka" and settings.mysuka_status_url:
            now = datetime.now(timezone.utc)
            last_check = session_row.last_central_check_at
            if last_check is not None and last_check.tzinfo is None:
                last_check = last_check.replace(tzinfo=timezone.utc)
            needs_check = (
                last_check is None
                or (now - last_check) >= timedelta(seconds=settings.session_central_check_seconds)
            )
            if needs_check:
                if not check_central_session_status(session_row, settings):
                    revoke_session(db, session_row)
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Sesi pusat My-SUKA tidak lagi aktif.",
                    )
                session_row.last_central_check_at = now
                db.commit()

        if touch_activity and request.url.path not in NON_ACTIVITY_PATHS:
            touch_session_activity(db, session_row, settings)

        return CurrentUser(
            id=profile.id,
            role=profile.role,
            auth_source=session_row.auth_source,
            session_id=session_row.id,
        )

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi diperlukan.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials

    # Mendukung pengujian dev/dummy token eksplisit saat Supabase offline di lingkungan development
    if settings.dev_auth_enabled and token in DEV_TOKEN_ROLES:
        return CurrentUser(
            id=UUID("00000000-0000-0000-0000-000000000001"),
            role=DEV_TOKEN_ROLES[token],
        )

    try:
        response = get_supabase_auth_client().auth.get_user(token)
    except AuthApiError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except (AuthRetryableError, AuthError, httpx.HTTPError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Layanan autentikasi Supabase tidak dapat dijangkau.",
        ) from exc

    if response.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = UUID(response.user.id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identitas user tidak valid.",
        ) from exc

    try:
        profile = db.get(Profile, user_id)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Layanan profil tidak dapat dijangkau.",
        ) from exc

    if profile is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Profile user belum tersedia.")

    if getattr(profile, "is_active", True) is False or getattr(profile, "status", "active") != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akun Anda tidak aktif.")

    return CurrentUser(id=user_id, role=profile.role, auth_source="local")


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> CurrentUser:
    return _authenticate_request(request, credentials, db, touch_activity=True)


def get_current_user_no_touch(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> CurrentUser:
    return _authenticate_request(request, credentials, db, touch_activity=False)


def require_role(role: UserRole):
    def dependency(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current_user.role is not role:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akses tidak diizinkan.")
        return current_user

    return dependency
