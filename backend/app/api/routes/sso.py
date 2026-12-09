# backend/app/api/routes/sso.py
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.core.session import (
    create_user_session,
    revoke_sso_sessions_by_subject,
    set_session_cookies,
)
from app.db.session import get_db
from app.models.profile import Profile
from app.models.report import Report, ReportStatus
from app.models.sso import SsoReplayJti, SsoTransaction
from app.services.cleanup import maybe_purge
from app.services.sso import (
    SsoError,
    exchange_authorization_code,
    generate_pkce_pair,
    provision_or_get_sso_profile,
    validate_internal_return_to,
    verify_handoff_jwt,
    verify_logout_jwt,
    verify_widget_jwt,
)

router = APIRouter(tags=["sso"])

SSO_TX_COOKIE = "campusfix_sso_tx"


def _hash_browser_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sso_error_page(message: str, status_code: int) -> HTMLResponse:
    safe_msg = (
        message.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    html = f"""<!DOCTYPE html>
<html lang="id">
<head><meta charset="UTF-8"><title>SSO Error - CampusFix</title></head>
<body style="font-family:sans-serif;max-width:480px;margin:4rem auto;padding:1rem;">
  <h2>Autentikasi My-SUKA Gagal</h2>
  <p>{safe_msg}</p>
  <p><a href="https://mysuka.web.id/dashboard">Kembali ke My-SUKA</a></p>
</body>
</html>"""
    return HTMLResponse(content=html, status_code=status_code)


@router.get(
    "/campusfix/sso-start",
    dependencies=[Depends(rate_limit("sso_login", 30, 60))],
)
@router.get(
    "/campusfix/sso/login",
    dependencies=[Depends(rate_limit("sso_login", 30, 60))],
)
def sso_login(
    return_to: str | None = Query(None),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.sso_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SSO My-SUKA belum diaktifkan.",
        )

    maybe_purge(db)

    state = secrets.token_urlsafe(32)
    verifier, challenge = generate_pkce_pair()
    browser_token = secrets.token_urlsafe(32)
    safe_return = validate_internal_return_to(return_to, settings.mysuka_dashboard_path)

    tx = SsoTransaction(
        state=state,
        code_verifier=verifier,
        browser_token_hash=_hash_browser_token(browser_token),
        return_to=safe_return,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    db.add(tx)
    db.commit()

    query = urlencode(
        {
            "app": settings.mysuka_client_id,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    redirect = RedirectResponse(
        url=f"{settings.mysuka_launch_url}?{query}",
        status_code=status.HTTP_302_FOUND,
    )
    redirect.set_cookie(
        key=SSO_TX_COOKIE,
        value=browser_token,
        max_age=300,
        path=settings.session_cookie_path,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return redirect


@router.get(
    "/campusfix/sso-callback",
    dependencies=[Depends(rate_limit("sso_callback", 30, 60))],
)
def sso_callback(
    request: Request,
    code: str | None = Query(None),
    state: str | None = Query(None),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.sso_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SSO My-SUKA belum diaktifkan.",
        )

    if not code or not state:
        return _sso_error_page("Parameter callback SSO tidak lengkap.", 400)

    browser_token = request.cookies.get(SSO_TX_COOKIE, "")
    if not browser_token:
        return _sso_error_page("Transaksi SSO browser tidak ditemukan.", 400)

    tx = db.scalar(select(SsoTransaction).where(SsoTransaction.state == state))
    now = datetime.now(timezone.utc)
    if (
        tx is None
        or tx.used_at is not None
        or _as_utc(tx.expires_at) <= now
        or not hmac.compare_digest(tx.browser_token_hash, _hash_browser_token(browser_token))
    ):
        return _sso_error_page("State SSO tidak valid atau sudah kedaluwarsa.", 400)

    tx.used_at = now
    db.commit()

    try:
        handoff_jwt = exchange_authorization_code(code, tx.code_verifier, settings)
        claims = verify_handoff_jwt(handoff_jwt, settings, db)
        sub = claims["sub"]
        from uuid import UUID

        sub_uuid = UUID(str(sub))
        profile = provision_or_get_sso_profile(db, sub_uuid, claims["profile"], settings)
        raw_session, session_row = create_user_session(
            db,
            profile_id=profile.id,
            auth_source="mysuka",
            settings=settings,
            mysuka_sub=sub_uuid,
            mysuka_sid=str(claims["sid"]) if claims.get("sid") else None,
        )
    except SsoError as exc:
        return _sso_error_page(exc.message, exc.status_code)

    target = validate_internal_return_to(tx.return_to, settings.mysuka_dashboard_path)
    redirect = RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)
    set_session_cookies(redirect, raw_session, session_row.csrf_token, settings)
    redirect.delete_cookie(
        key=SSO_TX_COOKIE,
        path=settings.session_cookie_path,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return redirect


@router.get(
    "/campusfix/api/widget/summary",
    # Semua panggilan datang dari portal (satu IP), jadi batasnya longgar.
    dependencies=[Depends(rate_limit("sso_widget", 600, 60))],
)
def widget_summary(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    if not settings.sso_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SSO My-SUKA belum diaktifkan.",
        )

    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Token widget diperlukan.")
    try:
        sub = verify_widget_jwt(token.strip(), settings)
    except SsoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    active_count = 0
    reports: list[Report] = []
    profile = db.scalar(select(Profile).where(Profile.mysuka_user_id == sub))
    if profile is not None and profile.is_active and profile.status == "active":
        active_count = db.scalar(
            select(func.count())
            .select_from(Report)
            .where(
                Report.reporter_id == profile.id,
                Report.status.in_([ReportStatus.PENDING, ReportStatus.ACCEPTED]),
            )
        )
        reports = list(
            db.scalars(
                select(Report)
                .where(Report.reporter_id == profile.id)
                .order_by(Report.updated_at.desc())
                .limit(10)
            )
        )

    response.headers["Cache-Control"] = "no-store"
    return {
        "status": "success",
        "data": {
            "summary_title": "Laporan Saya",
            "active_count": active_count,
            "count_label": "Laporan Aktif",
            "recent_items": [
                {
                    "id": str(report.id),
                    "title": f"{report.final_category.value} - {report.location}"[:80],
                    "subtitle": report.status.value,
                    "updated_at": _as_utc(report.updated_at).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                for report in reports
            ],
            "action_url": "/campusfix/dashboard",
        },
    }


@router.post(
    "/campusfix/api/backchannel-logout",
    dependencies=[Depends(rate_limit("sso_backchannel", 60, 60))],
)
@router.post(
    "/campusfix/sso/backchannel-logout",
    dependencies=[Depends(rate_limit("sso_backchannel", 60, 60))],
)
def sso_backchannel_logout(
    request: Request,
    payload: dict | None = Body(default=None),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    settings = get_settings()
    if not settings.sso_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SSO My-SUKA belum diaktifkan.",
        )

    logout_token = None
    if isinstance(payload, dict):
        logout_token = payload.get("logout_token") or payload.get("token")
    if not logout_token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            logout_token = auth_header[7:].strip()

    if not logout_token or not isinstance(logout_token, str):
        raise HTTPException(status_code=400, detail="logout_token diperlukan.")

    try:
        sub, sid, already_processed, jti = verify_logout_jwt(logout_token, settings, db)
    except SsoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    if already_processed:
        return {"status": "ok", "revoked": 0, "idempotent": True}

    try:
        revoked_count = revoke_sso_sessions_by_subject(db, sub, sid, commit=False)
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.scalar(select(SsoReplayJti.jti).where(SsoReplayJti.jti == jti)) is not None:
            return {"status": "ok", "revoked": 0, "idempotent": True}
        raise
    except Exception:
        db.rollback()
        raise

    return {"status": "ok", "revoked": revoked_count, "idempotent": False}
