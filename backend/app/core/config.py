# backend/app/core/config.py
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_DEFAULT_ENV = _BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "backend/.env"), extra="ignore")

    app_env: str = "production"
    # Gerbang tambahan untuk token mock/fallback offline. Harus true DAN app_env=development.
    allow_dev_auth: bool = False
    dev_admin_email: str = "dev-admin@campusfix.local"
    # Muat model AI saat server start agar request prediksi pertama tidak lambat.
    preload_model: bool = True
    cors_origins: str = "http://localhost:5500"

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "report-photos"

    database_url: str = ""
    db_pool_size: int = 5
    db_max_overflow: int = 5
    # Daur ulang koneksi (detik) agar tidak memakai koneksi yang sudah ditutup pooler.
    db_pool_recycle: int = 1800
    max_upload_mb: int = 5

    # My-SUKA SSO configuration
    sso_enabled: bool = False
    mysuka_issuer: str = "https://mysuka.web.id"
    mysuka_client_id: str = "campusfix"
    mysuka_client_secret: str = ""
    mysuka_callback_url: str = "https://mysuka.web.id/campusfix/sso-callback"
    mysuka_jwks_url: str = "https://mysuka.web.id/.well-known/jwks.json"
    mysuka_launch_url: str = "https://mysuka.web.id/api/sso/launch"
    mysuka_exchange_url: str = "https://mysuka.web.id/api/sso/exchange"
    mysuka_portal_dashboard_url: str = "https://mysuka.web.id/dashboard"
    mysuka_dashboard_path: str = "/campusfix/dashboard"
    mysuka_status_url: str = ""
    mysuka_activity_url: str = ""
    local_login_allowed_emails: str = ""
    disable_public_register: bool = True

    # Server-side session & cookie configuration
    session_secret: str = ""
    session_cookie_name: str = "campusfix_session"
    csrf_cookie_name: str = "campusfix_csrf"
    session_cookie_secure: bool = True
    session_cookie_samesite: str = "lax"
    session_cookie_path: str = "/"
    session_idle_minutes: int = 30
    session_idle_warning_minutes: int = 2
    session_absolute_hours: int = 8
    session_central_check_seconds: int = 180
    # Toleransi bila My-SUKA tidak terjangkau saat validasi status; lewat batas ini sesi dicabut (fail closed).
    session_central_grace_seconds: int = 900
    session_central_retry_seconds: int = 60
    sso_clock_skew_seconds: int = 30

    @property
    def local_login_allowlist(self) -> set[str]:
        return {
            e.strip().lower()
            for e in self.local_login_allowed_emails.split(",")
            if e.strip()
        }

    @property
    def dev_auth_enabled(self) -> bool:
        return self.app_env == "development" and self.allow_dev_auth

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
