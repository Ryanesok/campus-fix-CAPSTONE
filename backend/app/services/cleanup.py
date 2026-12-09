# backend/app/services/cleanup.py
"""Purge expired SSO rows (D7). Safe to call often; throttled per process."""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_
from sqlalchemy.orm import Session

from app.models.sso import SsoReplayJti, SsoTransaction, UserSession

logger = logging.getLogger(__name__)

PURGE_INTERVAL_SECONDS = 600
# Keep revoked/expired sessions briefly for audit and debugging.
SESSION_RETENTION = timedelta(days=7)

_lock = threading.Lock()
_last_run = 0.0


def purge_expired_sso_rows(db: Session, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    counts = {}
    counts["transactions"] = db.execute(
        delete(SsoTransaction).where(SsoTransaction.expires_at < now)
    ).rowcount or 0
    counts["replay_jtis"] = db.execute(
        delete(SsoReplayJti).where(SsoReplayJti.expires_at < now)
    ).rowcount or 0
    cutoff = now - SESSION_RETENTION
    counts["sessions"] = db.execute(
        delete(UserSession).where(
            or_(
                UserSession.absolute_expires_at < cutoff,
                UserSession.revoked_at < cutoff,
            )
        )
    ).rowcount or 0
    db.commit()
    return counts


def maybe_purge(db: Session) -> None:
    """Run the purge at most once per interval per process; never raises."""
    global _last_run
    with _lock:
        if time.monotonic() - _last_run < PURGE_INTERVAL_SECONDS:
            return
        _last_run = time.monotonic()
    try:
        counts = purge_expired_sso_rows(db)
        if any(counts.values()):
            logger.info("Purge SSO: %s", counts)
    except Exception:
        db.rollback()
        logger.warning("Purge SSO gagal", exc_info=True)
