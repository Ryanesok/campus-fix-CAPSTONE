# backend/app/main.py
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, health, predictions, reports, stats
from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


def _preload_model() -> None:
    from app.ai.loader import get_model

    get_model()


@asynccontextmanager
async def lifespan(_app: FastAPI):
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
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(predictions.router)
app.include_router(reports.router)
app.include_router(stats.router)
