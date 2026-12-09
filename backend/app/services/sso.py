# backend/app/services/sso.py
import base64
import hashlib
import json
import logging
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from supabase import Client, create_client

from app.core.config import Settings
from app.models.profile import Profile, UserRole
from app.models.sso import AccountLinkReview, SsoReplayJti, UserSession

logger = logging.getLogger(__name__)


class SsoError(Exception):
    """Safe, user-facing SSO error without internal secret/detail leaks."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class JwksClient:
    """Thread-safe JWKS cache that refreshes on unknown key IDs and fails closed."""

    def __init__(self, ttl_seconds: int = 300) -> None:
        self._lock = threading.Lock()
        self._ttl = ttl_seconds
        self._keys: dict[str, object] = {}
        self._fetched_at: float = 0.0
        self._url: str = ""

    def clear(self) -> None:
        with self._lock:
            self._keys.clear()
            self._fetched_at = 0.0
            self._url = ""

    def warm(self, jwks_url: str) -> int:
        """Fetch and cache signing keys ahead of the first request. Returns the key count.

        Raises SsoError if My-SUKA is unreachable; callers decide whether that is fatal.
        """
        keys = self._fetch_keys(jwks_url)
        with self._lock:
            self._url = jwks_url
            self._keys = keys
            self._fetched_at = time.monotonic()
        return len(keys)

    def _fetch_keys(self, jwks_url: str) -> dict[str, object]:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(jwks_url)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.warning("Gagal mengambil JWKS dari %s: %s", jwks_url, type(exc).__name__)
            raise SsoError("Layanan verifikasi identitas tidak tersedia.", 503) from exc

        keys: dict[str, object] = {}
        for jwk_dict in data.get("keys", []):
            kid = jwk_dict.get("kid")
            if not kid or jwk_dict.get("kty") != "RSA":
                continue
            try:
                keys[str(kid)] = RSAAlgorithm.from_jwk(json.dumps(jwk_dict))
            except Exception:
                continue
        return keys

    def get_signing_key(self, jwks_url: str, kid: str) -> object:
        now = time.monotonic()
        with self._lock:
            cache_valid = (
                self._url == jwks_url
                and (now - self._fetched_at) < self._ttl
                and kid in self._keys
            )
            if cache_valid:
                return self._keys[kid]

        keys = self._fetch_keys(jwks_url)
        with self._lock:
            self._url = jwks_url
            self._keys = keys
            self._fetched_at = time.monotonic()
            key = self._keys.get(kid)

        if key is None:
            raise SsoError("Kunci verifikasi token tidak dikenali.", 401)
        return key


jwks_client = JwksClient()


def generate_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def validate_internal_return_to(return_to: str | None, default_path: str) -> str:
    if not return_to:
        return default_path
    candidate = return_to.strip()
    if (
        len(candidate) > 512
        or not candidate.startswith("/")
        or candidate.startswith("//")
        or "\\" in candidate
        or "\r" in candidate
        or "\n" in candidate
    ):
        return default_path
    return candidate


def _decode_rs256_jwt(token: str, settings: Settings, *, require_jti: bool = True) -> dict:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise SsoError("Token SSO tidak valid.", 401) from exc

    if header.get("alg") != "RS256":
        raise SsoError("Algoritma token tidak diizinkan.", 401)

    kid = header.get("kid")
    if not kid or not isinstance(kid, str):
        raise SsoError("Header token tidak lengkap.", 401)

    signing_key = jwks_client.get_signing_key(settings.mysuka_jwks_url, kid)

    try:
        claims = jwt.decode(
            token,
            key=signing_key,
            algorithms=["RS256"],
            audience=settings.mysuka_client_id,
            issuer=settings.mysuka_issuer,
            leeway=settings.sso_clock_skew_seconds,
            options={
                "require": ["iss", "aud", "sub", "iat", "exp"] + (["jti"] if require_jti else [])
            },
        )
    except jwt.InvalidTokenError as exc:
        raise SsoError("Token SSO tidak valid atau kedaluwarsa.", 401) from exc

    now_ts = int(time.time())
    iat = claims.get("iat")
    if not isinstance(iat, (int, float)) or iat > now_ts + settings.sso_clock_skew_seconds:
        raise SsoError("Waktu penerbitan token tidak valid.", 401)

    return claims


def _record_jti(
    db: Session,
    jti: str,
    token_type: str,
    exp_ts: int | float,
    *,
    clock_skew_seconds: int = 0,
    commit: bool = True,
) -> bool:
    """Record a token jti for replay protection. Returns False if already seen."""
    if db.scalar(select(SsoReplayJti.jti).where(SsoReplayJti.jti == jti)) is not None:
        return False
    exp_dt = datetime.fromtimestamp(float(exp_ts) + clock_skew_seconds, tz=timezone.utc)
    entry = SsoReplayJti(jti=jti, token_type=token_type, expires_at=exp_dt)
    db.add(entry)
    if not commit:
        return True
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def verify_handoff_jwt(token: str, settings: Settings, db: Session) -> dict:
    claims = _decode_rs256_jwt(token, settings)

    if claims.get("typ") != "mysuka_sso":
        raise SsoError("Tipe token SSO tidak valid.", 401)
    if claims.get("service_id") != settings.mysuka_client_id:
        raise SsoError("Service ID token tidak sesuai.", 401)

    try:
        UUID(str(claims["sub"]))
    except ValueError as exc:
        raise SsoError("Subject token tidak valid.", 401) from exc

    profile = claims.get("profile")
    if not isinstance(profile, dict) or profile.get("status") != "active":
        raise SsoError("Akun My-SUKA tidak aktif atau tidak diizinkan.", 403)

    if not _record_jti(
        db,
        str(claims["jti"]),
        "mysuka_sso",
        claims["exp"],
        clock_skew_seconds=settings.sso_clock_skew_seconds,
    ):
        raise SsoError("Token SSO sudah pernah digunakan.", 401)

    return claims


def verify_widget_jwt(token: str, settings: Settings) -> UUID:
    """Verify a portal widget token and return its subject. Reusable until exp."""
    claims = _decode_rs256_jwt(token, settings, require_jti=False)

    if claims.get("typ") != "mysuka_widget":
        raise SsoError("Tipe token widget tidak valid.", 401)
    if claims.get("service_id") != settings.mysuka_client_id:
        raise SsoError("Service ID token tidak sesuai.", 401)

    exp = claims["exp"]
    if not isinstance(exp, (int, float)) or exp - claims["iat"] > 60:
        raise SsoError("Masa berlaku token widget tidak valid.", 401)

    profile = claims.get("profile")
    if not isinstance(profile, dict) or profile.get("status") != "active":
        raise SsoError("Akun My-SUKA tidak aktif atau tidak diizinkan.", 401)

    try:
        return UUID(str(claims["sub"]))
    except ValueError as exc:
        raise SsoError("Subject token tidak valid.", 401) from exc


def verify_logout_jwt(
    token: str, settings: Settings, db: Session
) -> tuple[UUID, str | None, bool, str]:
    claims = _decode_rs256_jwt(token, settings)

    if claims.get("typ") != "mysuka_backchannel_logout":
        raise SsoError("Tipe token logout tidak valid.", 401)

    try:
        sub = UUID(str(claims["sub"]))
    except ValueError as exc:
        raise SsoError("Subject token logout tidak valid.", 401) from exc

    sid = claims.get("sid")
    sid_str = str(sid) if sid else None
    jti = str(claims["jti"])
    is_new = _record_jti(
        db,
        jti,
        "mysuka_backchannel_logout",
        claims["exp"],
        clock_skew_seconds=settings.sso_clock_skew_seconds,
        commit=False,
    )
    return sub, sid_str, not is_new, jti


def exchange_authorization_code(code: str, code_verifier: str, settings: Settings) -> str:
    payload = {
        "grant_type": "authorization_code",
        "client_id": settings.mysuka_client_id,
        "client_secret": settings.mysuka_client_secret,
        "code": code,
        "redirect_uri": settings.mysuka_callback_url,
        "code_verifier": code_verifier,
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(settings.mysuka_exchange_url, json=payload)
    except Exception as exc:
        logger.warning("Kegagalan koneksi saat exchange SSO: %s", type(exc).__name__)
        raise SsoError("Layanan SSO My-SUKA tidak dapat dijangkau.", 502) from exc

    if resp.status_code != 200:
        err_code = "server_error"
        try:
            err_code = str(resp.json().get("error") or "server_error")
        except Exception:
            pass
        if err_code in {"invalid_grant", "invalid_request"}:
            raise SsoError("Kode autentikasi tidak valid atau kedaluwarsa.", 400)
        if err_code == "access_denied":
            raise SsoError("Akses SSO ditolak.", 403)
        if err_code == "rate_limited":
            raise SsoError("Terlalu banyak percobaan SSO. Coba lagi nanti.", 429)
        raise SsoError("Pertukaran kode SSO gagal.", 502)

    data = resp.json()
    access_token = data.get("access_token")
    if not access_token or not isinstance(access_token, str):
        raise SsoError("Respons token SSO tidak valid.", 502)
    return access_token


def get_supabase_admin_client(settings: Settings) -> Client:
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise SsoError("Layanan provisioning akun belum dikonfigurasi.", 503)
    return create_client(settings.supabase_url, settings.supabase_service_role_key)


def _sync_profile_snapshot(profile: Profile, profile_claims: dict) -> None:
    if profile_claims.get("name"):
        profile.full_name = str(profile_claims["name"])[:120]
    if profile_claims.get("email"):
        profile.email = str(profile_claims["email"])[:320]
    if profile_claims.get("nim_nip") is not None:
        profile.nim_nip = str(profile_claims["nim_nip"])[:64] or None
    if profile_claims.get("photo_url") is not None:
        profile.photo_url = str(profile_claims["photo_url"]) or None


def provision_or_get_sso_profile(
    db: Session, sub: UUID, profile_claims: dict, settings: Settings
) -> Profile:
    existing = db.scalar(select(Profile).where(Profile.mysuka_user_id == sub))
    if existing is not None:
        if not existing.is_active or existing.status != "active":
            raise SsoError("Akun CampusFix Anda sedang dinonaktifkan.", 403)
        _sync_profile_snapshot(existing, profile_claims)
        db.commit()
        db.refresh(existing)
        return existing

    # Cek konflik akun lokal tanpa auto-merge (D1 / Contract 7.3)
    email = str(profile_claims.get("email") or "").strip().lower() or None
    nim_nip = str(profile_claims.get("nim_nip") or "").strip() or None
    if email:
        local_matches = list(
            db.scalars(
                select(Profile).where(
                    Profile.email == email,
                    Profile.mysuka_user_id.is_(None),
                )
            )
        )
        if local_matches:
            existing_review = db.scalar(
                select(AccountLinkReview).where(
                    AccountLinkReview.mysuka_sub == sub,
                    AccountLinkReview.status == "pending",
                )
            )
            if existing_review is None:
                review = AccountLinkReview(
                    mysuka_sub=sub,
                    candidate_email=email,
                    candidate_nim_nip=nim_nip,
                    reason="existing_local_email_match"
                    if len(local_matches) == 1
                    else "multiple_local_email_matches",
                    status="pending",
                )
                db.add(review)
                try:
                    db.commit()
                except IntegrityError:
                    # Login bersamaan sudah membuat review pending untuk sub ini.
                    db.rollback()
            raise SsoError(
                "Akun lokal dengan email yang sama memerlukan rekonsiliasi admin.", 409
            )

    # Buat user di Supabase Auth via Admin API (tanpa password)
    admin_client = get_supabase_admin_client(settings)
    full_name = str(profile_claims.get("name") or "")[:120]
    synthetic_email = email or f"sso-{sub}@mysuka.local"

    try:
        created = admin_client.auth.admin.create_user(
            {
                "email": synthetic_email,
                "email_confirm": True,
                "user_metadata": {"full_name": full_name, "mysuka_sub": str(sub)},
            }
        )
        auth_user_id = UUID(str(created.user.id))
    except Exception as exc:
        logger.error("Gagal membuat user Supabase Auth untuk SSO: %s", type(exc).__name__)
        raise SsoError("Gagal menyiapkan akun pengguna.", 502) from exc

    try:
        profile = db.get(Profile, auth_user_id)
        if profile is None:
            profile = Profile(
                id=auth_user_id,
                full_name=full_name,
                role=UserRole.REPORTER,
                is_active=True,
                mysuka_user_id=sub,
                auth_source="mysuka",
                email=email,
                nim_nip=nim_nip,
                photo_url=profile_claims.get("photo_url"),
                status="active",
            )
            db.add(profile)
        else:
            profile.mysuka_user_id = sub
            profile.auth_source = "mysuka"
            profile.role = profile.role or UserRole.REPORTER
            _sync_profile_snapshot(profile, profile_claims)
        db.commit()
        db.refresh(profile)
        return profile
    except IntegrityError:
        db.rollback()
        # Race condition: login bersamaan untuk sub yang sama
        try:
            admin_client.auth.admin.delete_user(str(auth_user_id))
        except Exception:
            logger.warning("Gagal cleanup orphan Supabase user %s", auth_user_id)
        winner = db.scalar(select(Profile).where(Profile.mysuka_user_id == sub))
        if winner is not None:
            return winner
        raise SsoError("Gagal menautkan akun SSO.", 409)
    except Exception as exc:
        db.rollback()
        try:
            admin_client.auth.admin.delete_user(str(auth_user_id))
        except Exception:
            logger.warning("Gagal cleanup orphan Supabase user %s", auth_user_id)
        raise SsoError("Gagal menyimpan profil pengguna.", 500) from exc


def check_central_session_status(session_row: UserSession, settings: Settings) -> bool | None:
    """Validate central My-SUKA session status when MYSUKA_STATUS_URL is configured (D5).

    Returns True (active), False (inactive/denied) or None (My-SUKA unreachable; the
    caller applies a bounded grace period and then fails closed).
    """
    if session_row.auth_source != "mysuka" or not settings.mysuka_status_url:
        return True
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(
                settings.mysuka_status_url,
                json={
                    "client_id": settings.mysuka_client_id,
                    "client_secret": settings.mysuka_client_secret,
                    "sub": str(session_row.mysuka_sub),
                    "sid": session_row.mysuka_sid,
                },
            )
        if resp.status_code == 429 or resp.status_code >= 500:
            # Gangguan sementara di My-SUKA: pemanggil memakai masa toleransi.
            logger.warning("Status sesi pusat My-SUKA tidak tersedia: HTTP %s", resp.status_code)
            return None
        if resp.status_code != 200:
            return False
        data = resp.json()
        return bool(data.get("active", False))
    except Exception:
        logger.warning("Gagal memvalidasi status sesi pusat My-SUKA")
        return None


_ACTIVITY_MIN_INTERVAL_SECONDS = 60.0
_ACTIVITY_PRUNE_THRESHOLD = 1000
_activity_lock = threading.Lock()
_activity_last_sent: dict[str, float] = {}


def _activity_throttled(sid: str) -> bool:
    """Return True if activity for this sid was already reported within the last minute.

    In-process only: each worker keeps its own counter (no migration needed).
    """
    now = time.monotonic()
    with _activity_lock:
        last = _activity_last_sent.get(sid)
        if last is not None and now - last < _ACTIVITY_MIN_INTERVAL_SECONDS:
            return True
        if len(_activity_last_sent) >= _ACTIVITY_PRUNE_THRESHOLD:
            for key in [
                k
                for k, ts in _activity_last_sent.items()
                if now - ts >= _ACTIVITY_MIN_INTERVAL_SECONDS
            ]:
                del _activity_last_sent[key]
        _activity_last_sent[sid] = now
        return False


def report_meaningful_activity(
    session_row: UserSession, action: str, settings: Settings
) -> None:
    """Report meaningful user activity to My-SUKA when MYSUKA_ACTIVITY_URL is configured (D5).

    The payload carries only client_id, client_secret, sub and sid (`action` is kept in the
    signature for callers but is not sent). Sessions without a sid are skipped, and reports
    are limited to one per minute per sid.
    """
    if session_row.auth_source != "mysuka" or not settings.mysuka_activity_url:
        return
    sid = session_row.mysuka_sid
    if not sid:
        return
    if _activity_throttled(sid):
        return
    try:
        with httpx.Client(timeout=3.0) as client:
            client.post(
                settings.mysuka_activity_url,
                json={
                    "client_id": settings.mysuka_client_id,
                    "client_secret": settings.mysuka_client_secret,
                    "sub": str(session_row.mysuka_sub),
                    "sid": sid,
                },
            )
    except Exception:
        logger.debug("Gagal mengirim aktivitas SSO ke My-SUKA", exc_info=True)
