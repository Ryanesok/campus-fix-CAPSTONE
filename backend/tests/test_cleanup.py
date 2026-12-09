# backend/tests/test_cleanup.py
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select

from app.models import Profile, UserRole, UserSession
from app.models.sso import SsoReplayJti, SsoTransaction
from app.services import cleanup
from app.services.cleanup import maybe_purge, purge_expired_sso_rows
from app.services.sso import _record_jti

from tests.test_sso import _sso_settings, db_session  # noqa: F401
from app.core.session import create_user_session


def _tx(state, expires_at):
    return SsoTransaction(
        state=state,
        code_verifier="v",
        browser_token_hash="h" * 64,
        expires_at=expires_at,
    )


def test_purge_removes_expired_rows_and_keeps_live_ones(db_session):  # noqa: F811
    now = datetime.now(timezone.utc)
    db_session.add_all(
        [
            _tx("old", now - timedelta(minutes=1)),
            _tx("live", now + timedelta(minutes=5)),
            SsoReplayJti(jti="old-jti", token_type="mysuka_sso", expires_at=now - timedelta(seconds=5)),
            SsoReplayJti(jti="live-jti", token_type="mysuka_sso", expires_at=now + timedelta(seconds=60)),
        ]
    )
    profile = Profile(id=uuid4(), role=UserRole.REPORTER, auth_source="local")
    db_session.add(profile)
    db_session.commit()

    settings = _sso_settings()
    _, stale = create_user_session(db_session, profile_id=profile.id, auth_source="local", settings=settings)
    _, fresh = create_user_session(db_session, profile_id=profile.id, auth_source="local", settings=settings)
    stale.revoked_at = now - timedelta(days=8)
    db_session.commit()

    counts = purge_expired_sso_rows(db_session, now)
    assert counts == {"transactions": 1, "replay_jtis": 1, "sessions": 1}
    assert [t.state for t in db_session.scalars(select(SsoTransaction))] == ["live"]
    assert [j.jti for j in db_session.scalars(select(SsoReplayJti))] == ["live-jti"]
    remaining = [s.id for s in db_session.scalars(select(UserSession))]
    assert remaining == [fresh.id]


def test_maybe_purge_is_throttled(db_session, monkeypatch):  # noqa: F811
    calls = []
    monkeypatch.setattr(cleanup, "purge_expired_sso_rows", lambda db: calls.append(1) or {})
    monkeypatch.setattr(cleanup, "_last_run", 0.0)
    maybe_purge(db_session)
    maybe_purge(db_session)
    assert len(calls) == 1


def test_replay_jti_survives_cleanup_while_token_is_valid_with_clock_skew(db_session):  # noqa: F811
    now = datetime.now(timezone.utc)
    settings = _sso_settings(sso_clock_skew_seconds=30)
    token_exp = int(now.timestamp()) - 5
    _record_jti(
        db_session,
        "valid-with-skew",
        "mysuka_sso",
        token_exp,
        clock_skew_seconds=settings.sso_clock_skew_seconds,
    )
    db_session.commit()

    purge_expired_sso_rows(db_session, now)

    entry = db_session.get(SsoReplayJti, "valid-with-skew")
    assert entry is not None
    expires_at = entry.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    assert expires_at >= datetime.fromtimestamp(
        token_exp + settings.sso_clock_skew_seconds, timezone.utc
    )
