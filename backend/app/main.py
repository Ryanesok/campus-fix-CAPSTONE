# backend/app/main.py
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import auth, health, predictions, reports, sso, stats
from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


def _preload_model() -> None:
    from app.ai.loader import get_model

    get_model()


def _warm_jwks() -> None:
    from app.services.sso import jwks_client

    current = get_settings()
    if not current.sso_enabled or not current.mysuka_jwks_url.strip():
        return
    count = jwks_client.warm(current.mysuka_jwks_url)
    logger.info("JWKS My-SUKA dimuat saat startup: %s kunci", count)


def validate_startup_security() -> None:
    current = get_settings()
    if current.app_env.strip().lower() == "production" and current.allow_dev_auth:
        raise RuntimeError("ALLOW_DEV_AUTH tidak boleh bernilai true saat APP_ENV=production.")
    if current.sso_enabled:
        required = {
            "MYSUKA_ISSUER": current.mysuka_issuer,
            "MYSUKA_CLIENT_ID": current.mysuka_client_id,
            "MYSUKA_CLIENT_SECRET": current.mysuka_client_secret,
            "MYSUKA_CALLBACK_URL": current.mysuka_callback_url,
            "MYSUKA_JWKS_URL": current.mysuka_jwks_url,
            "MYSUKA_LAUNCH_URL": current.mysuka_launch_url,
            "MYSUKA_EXCHANGE_URL": current.mysuka_exchange_url,
            "SESSION_SECRET": current.session_secret,
        }
        missing = [name for name, val in required.items() if not str(val).strip()]
        if missing:
            raise RuntimeError(
                f"SSO_ENABLED=true tetapi konfigurasi berikut belum diisi: {', '.join(missing)}"
            )

        url_settings = {
            "MYSUKA_ISSUER": current.mysuka_issuer,
            "MYSUKA_CALLBACK_URL": current.mysuka_callback_url,
            "MYSUKA_JWKS_URL": current.mysuka_jwks_url,
            "MYSUKA_LAUNCH_URL": current.mysuka_launch_url,
            "MYSUKA_EXCHANGE_URL": current.mysuka_exchange_url,
            "MYSUKA_STATUS_URL": current.mysuka_status_url,
            "MYSUKA_ACTIVITY_URL": current.mysuka_activity_url,
        }
        insecure = [
            name
            for name, val in url_settings.items()
            if str(val).strip() and not str(val).strip().lower().startswith("https://")
        ]
        if insecure and current.app_env.strip().lower() == "production":
            raise RuntimeError(
                f"URL berikut harus memakai https:// di production: {', '.join(insecure)}"
            )

        if not current.mysuka_status_url.strip():
            logger.warning(
                "SSO aktif tanpa MYSUKA_STATUS_URL: validasi status sesi pusat nonaktif. "
                "Logout global hanya bergantung pada back-channel logout (gap D5)."
            )
        if not current.mysuka_activity_url.strip():
            logger.warning(
                "SSO aktif tanpa MYSUKA_ACTIVITY_URL: aktivitas pengguna tidak dilaporkan "
                "ke My-SUKA, idle timer pusat tidak tersinkron (gap D5)."
            )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_startup_security()
    try:
        await run_in_threadpool(_warm_jwks)
    except Exception:
        # Server tetap start; JWKS akan diambil lagi saat request pertama.
        logger.warning("Gagal memanaskan cache JWKS saat startup", exc_info=True)
    if settings.preload_model:
        try:
            await run_in_threadpool(_preload_model)
        except Exception:
            # Server tetap start; model akan dicoba dimuat lagi saat request pertama.
            logger.exception("Gagal memuat model AI saat startup")
    yield


app = FastAPI(title="Campus Fix API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Terjadi kesalahan internal pada server."},
    )

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(sso.router)
app.include_router(predictions.router)
app.include_router(reports.router)
app.include_router(stats.router)
