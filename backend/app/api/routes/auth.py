# backend/app/api/routes/auth.py
import hashlib
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
import httpx
from sqlalchemy.orm import Session
from supabase_auth.errors import AuthApiError, AuthError, AuthRetryableError

from app.core.auth import (
    CurrentUser,
    get_current_user,
    get_supabase_auth_client,
)
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.core.session import (
    clear_session_cookies,
    create_user_session,
    get_active_session,
    revoke_session,
    set_session_cookies,
)
from app.db.session import get_db
from app.models import Profile, UserRole
from app.models.sso import UserSession
from app.schemas.auth import AuthResponse, AuthUserResponse, LoginRequest, RegisterRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

AUTH_UNREACHABLE_MESSAGE = (
    "Layanan autentikasi Supabase tidak dapat dijangkau. "
    "Periksa koneksi internet atau status project Supabase."
)


def _auth_error(exc: AuthApiError, generic_message: str = "Permintaan autentikasi gagal.") -> JSONResponse:
    raw_status = getattr(exc, "status", status.HTTP_400_BAD_REQUEST)
    response_status = raw_status if isinstance(raw_status, int) and 400 <= raw_status < 500 else status.HTTP_400_BAD_REQUEST
    return JSONResponse(
        status_code=response_status,
        content={"message": generic_message, "detail": generic_message},
    )


@router.post("/login", response_model=AuthResponse, dependencies=[Depends(rate_limit("auth_login", 15, 60))])
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse | JSONResponse:
    settings = get_settings()
    email_lower = str(payload.email).strip().lower()
    if email_lower not in settings.local_login_allowlist:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Login lokal hanya diizinkan untuk akun operasional terdaftar.",
        )

    try:
        result = get_supabase_auth_client().auth.sign_in_with_password(
            {"email": str(payload.email), "password": payload.password}
        )
        if result.user is None:
            raise HTTPException(status_code=401, detail="Email atau password salah.")
        if result.session is None or not result.session.access_token:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Sesi autentikasi tidak tersedia.",
            )

        user_id = UUID(result.user.id)

        try:
            profile = db.get(Profile, user_id)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Layanan profil tidak dapat dijangkau.",
            ) from exc

        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Profile user belum tersedia.",
            )

        if getattr(profile, "is_active", True) is False:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Akun Anda tidak aktif.",
            )

        if hasattr(db, "add") and hasattr(db, "commit"):
            raw_session, session_row = create_user_session(
                db,
                profile_id=user_id,
                auth_source="local",
                settings=settings,
            )
            set_session_cookies(response, raw_session, session_row.csrf_token, settings)

        return AuthResponse(
            token=result.session.access_token,
            user=AuthUserResponse(id=user_id, role=profile.role.value),
        )

    except AuthApiError as exc:
        return _auth_error(exc, "Email atau password salah.")

    except (AuthRetryableError, AuthError, httpx.HTTPError, OSError, RuntimeError) as exc:
        # Menangani kegagalan koneksi ke Supabase (mis. DNS getaddrinfo failed, 521 host unreachable, timeout)
        if settings.dev_auth_enabled:
            is_admin = str(payload.email).strip().lower() == settings.dev_admin_email.strip().lower()
            role = UserRole.ADMIN.value if is_admin else UserRole.REPORTER.value
            dev_user_id = UUID(bytes=hashlib.md5(str(payload.email).encode()).digest())
            dev_token = f"dev-mock-token-{role}"

            return AuthResponse(
                token=dev_token,
                user=AuthUserResponse(id=dev_user_id, role=role),
                message="Mode pengembangan: Login berhasil (koneksi Supabase offline).",
            )

        logger.error("Supabase tidak dapat dijangkau saat login: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"message": AUTH_UNREACHABLE_MESSAGE, "detail": AUTH_UNREACHABLE_MESSAGE},
        )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_register", 10, 60))],
)
def register(payload: RegisterRequest) -> AuthResponse | JSONResponse:
    settings = get_settings()
    if settings.disable_public_register:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Registrasi mandiri dinonaktifkan. Gunakan login My-SUKA.",
        )

    try:
        result = get_supabase_auth_client().auth.sign_up(
            {
                "email": str(payload.email),
                "password": payload.password,
                "options": {"data": {"full_name": payload.nama}},
            }
        )
        if result.user is None:
            raise HTTPException(status_code=400, detail="Pendaftaran gagal.")

        user_id = UUID(result.user.id)
        return AuthResponse(
            token=result.session.access_token if result.session else None,
            user=AuthUserResponse(id=user_id, role=UserRole.REPORTER.value),
            message="Pendaftaran berhasil.",
        )

    except AuthApiError as exc:
        return _auth_error(exc, "Pendaftaran gagal. Periksa kembali data yang dimasukkan.")

    except (AuthRetryableError, AuthError, httpx.HTTPError, OSError, RuntimeError) as exc:
        if settings.dev_auth_enabled:
            dev_user_id = UUID(bytes=hashlib.md5(str(payload.email).encode()).digest())
            return AuthResponse(
                token="dev-mock-token-reporter",
                user=AuthUserResponse(id=dev_user_id, role=UserRole.REPORTER.value),
                message="Pendaftaran berhasil (Mode Pengembangan).",
            )

        logger.error("Supabase tidak dapat dijangkau saat registrasi: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"message": AUTH_UNREACHABLE_MESSAGE, "detail": AUTH_UNREACHABLE_MESSAGE},
        )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    if current_user.session_id is not None:
        session_row = db.get(UserSession, current_user.session_id)
        if session_row is not None:
            revoke_session(db, session_row)
    clear_session_cookies(response, settings)
    return {"message": "Logout berhasil."}


@router.get("/me")
def get_me(
    request: Request,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    payload: dict = {
        "id": str(current_user.id),
        "role": current_user.role.value,
    }
    if current_user.session_id is not None:
        settings = get_settings()
        payload["auth_source"] = current_user.auth_source
        profile = db.get(Profile, current_user.id)
        if profile is not None:
            payload["profile"] = {
                "full_name": profile.full_name,
                "email": profile.email,
                "nim_nip": profile.nim_nip,
                "photo_url": profile.photo_url,
            }
        session_row = db.get(UserSession, current_user.session_id)
        if session_row is not None:
            payload["session"] = {
                "expires_at": session_row.expires_at.isoformat(),
                "absolute_expires_at": session_row.absolute_expires_at.isoformat(),
                "idle_warning_seconds": settings.session_idle_warning_minutes * 60,
            }
    return payload
