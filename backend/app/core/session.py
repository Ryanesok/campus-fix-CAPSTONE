# backend/app/core/session.py
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.sso import UserSession

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def create_user_session(
    db: Session,
    *,
    profile_id: UUID,
    auth_source: str,
    settings: Settings,
    mysuka_sub: UUID | None = None,
    mysuka_sid: str | None = None,
) -> tuple[str, UserSession]:
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    abs_exp = now + timedelta(hours=settings.session_absolute_hours)
    idle_exp = now + timedelta(minutes=settings.session_idle_minutes)

    session_row = UserSession(
        session_token_hash=hash_session_token(raw_token),
        profile_id=profile_id,
        auth_source=auth_source,
        mysuka_sub=mysuka_sub,
        mysuka_sid=mysuka_sid,
        csrf_token=csrf_token,
        last_activity_at=now,
        expires_at=min(idle_exp, abs_exp),
        absolute_expires_at=abs_exp,
        last_central_check_at=now if auth_source == "mysuka" else None,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    return raw_token, session_row


def set_session_cookies(
    response: Response, raw_token: str, csrf_token: str, settings: Settings
) -> None:
    max_age = settings.session_absolute_hours * 3600
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=max_age,
        path=settings.session_cookie_path,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite=settings.session_cookie_samesite,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        max_age=max_age,
        path=settings.session_cookie_path,
        secure=settings.session_cookie_secure,
        httponly=False,
        samesite=settings.session_cookie_samesite,
    )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    for name, httponly in (
        (settings.session_cookie_name, True),
        (settings.csrf_cookie_name, False),
    ):
        response.delete_cookie(
            key=name,
            path=settings.session_cookie_path,
            secure=settings.session_cookie_secure,
            httponly=httponly,
            samesite=settings.session_cookie_samesite,
        )


def get_active_session(db: Session, raw_token: str) -> UserSession | None:
    if not raw_token:
        return None
    token_hash = hash_session_token(raw_token)
    session_row = db.scalar(
        select(UserSession).where(UserSession.session_token_hash == token_hash)
    )
    if session_row is None or session_row.revoked_at is not None:
        return None
    now = datetime.now(timezone.utc)
    if _as_utc(session_row.expires_at) <= now or _as_utc(session_row.absolute_expires_at) <= now:
        return None
    return session_row


def touch_session_activity(db: Session, session_row: UserSession, settings: Settings) -> None:
    now = datetime.now(timezone.utc)
    abs_exp = _as_utc(session_row.absolute_expires_at)
    idle_exp = now + timedelta(minutes=settings.session_idle_minutes)
    session_row.last_activity_at = now
    session_row.expires_at = min(idle_exp, abs_exp)
    db.commit()


def revoke_session(db: Session, session_row: UserSession) -> None:
    if session_row.revoked_at is None:
        session_row.revoked_at = datetime.now(timezone.utc)
        db.commit()


def revoke_sso_sessions_by_subject(
    db: Session, mysuka_sub: UUID, mysuka_sid: str | None = None, *, commit: bool = True
) -> int:
    now = datetime.now(timezone.utc)
    stmt = (
        update(UserSession)
        .where(
            UserSession.auth_source == "mysuka",
            UserSession.mysuka_sub == mysuka_sub,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    if mysuka_sid:
        # Sesi tanpa sid (handoff JWT tidak wajib memuat sid) tetap dicabut agar
        # logout global tidak gagal diam-diam.
        stmt = stmt.where(
            (UserSession.mysuka_sid == mysuka_sid) | (UserSession.mysuka_sid.is_(None))
        )
    result = db.execute(stmt)
    if commit:
        db.commit()
    return int(result.rowcount or 0)


def verify_csrf(request: Request, session_row: UserSession) -> None:
    if request.method.upper() not in UNSAFE_METHODS:
        return
    header_token = request.headers.get("X-CSRF-Token", "")
    if not header_token or not hmac.compare_digest(header_token, session_row.csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token tidak valid.",
        )
