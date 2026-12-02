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
