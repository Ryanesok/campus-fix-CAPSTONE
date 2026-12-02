# backend/app/api/routes/health.py
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai.loader import is_model_loaded
from app.db.session import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/health/ready")
def health_ready(db: Session = Depends(get_db)):
    """Cek kesiapan: database dapat dijangkau dan status model AI (tanpa memuatnya)."""
    model_loaded = is_model_loaded()
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check: database tidak dapat dijangkau")
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "database": False, "model_loaded": model_loaded},
        )
    return {"status": "ok", "database": True, "model_loaded": model_loaded}
