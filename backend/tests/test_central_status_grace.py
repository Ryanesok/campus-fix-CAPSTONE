# backend/tests/test_central_status_grace.py
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core import auth as core_auth
from app.core.session import create_user_session
from app.db.session import get_db
from app.main import app
from app.models import Profile, UserRole

from tests.test_sso import _sso_settings, db_session  # noqa: F401


def _setup(db, settings, last_check_age_minutes, last_attempt_age_seconds=None):
    profile = Profile(
        id=uuid4(),
        full_name="SSO User",
        role=UserRole.REPORTER,
        is_active=True,
        mysuka_user_id=uuid4(),
        auth_source="mysuka",
        status="active",
    )
    db.add(profile)
    db.commit()
    raw, sess = create_user_session(
        db,
        profile_id=profile.id,
        auth_source="mysuka",
        settings=settings,
        mysuka_sub=profile.mysuka_user_id,
        mysuka_sid="sid-1",
    )
    sess.last_central_check_at = datetime.now(timezone.utc) - timedelta(minutes=last_check_age_minutes)
    if last_attempt_age_seconds is not None:
        sess.last_central_attempt_at = datetime.now(timezone.utc) - timedelta(
            seconds=last_attempt_age_seconds
        )
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    client.cookies.set(settings.session_cookie_name, raw)
    return client, sess


def _call(client, settings, result):
    with patch.object(core_auth, "get_settings", return_value=settings), patch.object(
        core_auth, "check_central_session_status", return_value=result
    ) as status_check:
        response = client.get("/api/reports/me")
        return response, status_check.call_count


def test_unreachable_within_grace_keeps_session(db_session):  # noqa: F811
    settings = _sso_settings(mysuka_status_url="https://mysuka.web.id/api/sso/status")
    client, sess = _setup(db_session, settings, last_check_age_minutes=5)
    resp, _ = _call(client, settings, None)
    assert resp.status_code == 200
    db_session.refresh(sess)
    assert sess.revoked_at is None


def test_unreachable_past_grace_revokes_session(db_session):  # noqa: F811
    settings = _sso_settings(mysuka_status_url="https://mysuka.web.id/api/sso/status")
    client, sess = _setup(db_session, settings, last_check_age_minutes=30)
    resp, _ = _call(client, settings, None)
    assert resp.status_code == 401
    db_session.refresh(sess)
    assert sess.revoked_at is not None


def test_inactive_revokes_even_within_grace(db_session):  # noqa: F811
    settings = _sso_settings(mysuka_status_url="https://mysuka.web.id/api/sso/status")
    client, sess = _setup(db_session, settings, last_check_age_minutes=5)
    resp, _ = _call(client, settings, False)
    assert resp.status_code == 401
    db_session.refresh(sess)
    assert sess.revoked_at is not None


def test_two_requests_inside_retry_window_only_check_once(db_session):  # noqa: F811
    settings = _sso_settings(
        mysuka_status_url="https://mysuka.web.id/api/sso/status",
        session_central_retry_seconds=60,
    )
    client, sess = _setup(db_session, settings, last_check_age_minutes=5)

    first, first_calls = _call(client, settings, None)
    second, second_calls = _call(client, settings, None)

    assert first.status_code == second.status_code == 200
    assert first_calls + second_calls == 1
    db_session.refresh(sess)
    assert sess.last_central_attempt_at is not None
    assert sess.revoked_at is None


def test_request_after_retry_window_calls_status_again(db_session):  # noqa: F811
    settings = _sso_settings(
        mysuka_status_url="https://mysuka.web.id/api/sso/status",
        session_central_retry_seconds=60,
    )
    client, sess = _setup(
        db_session,
        settings,
        last_check_age_minutes=5,
        last_attempt_age_seconds=61,
    )

    response, calls = _call(client, settings, None)

    assert response.status_code == 200
    assert calls == 1
    db_session.refresh(sess)
    assert sess.last_central_attempt_at is not None
    assert (datetime.now(timezone.utc) - sess.last_central_attempt_at.replace(tzinfo=timezone.utc)).total_seconds() < 5


def test_throttled_request_past_grace_still_revokes_without_status_call(db_session):  # noqa: F811
    settings = _sso_settings(
        mysuka_status_url="https://mysuka.web.id/api/sso/status",
        session_central_retry_seconds=60,
        session_central_grace_seconds=900,
    )
    client, sess = _setup(
        db_session,
        settings,
        last_check_age_minutes=30,
        last_attempt_age_seconds=20,
    )

    response, calls = _call(client, settings, None)

    assert response.status_code == 401
    assert calls == 0
    db_session.refresh(sess)
    assert sess.revoked_at is not None


def test_successful_status_check_clears_failed_attempt_timestamp(db_session):  # noqa: F811
    settings = _sso_settings(
        mysuka_status_url="https://mysuka.web.id/api/sso/status",
        session_central_retry_seconds=60,
    )
    client, sess = _setup(
        db_session,
        settings,
        last_check_age_minutes=5,
        last_attempt_age_seconds=61,
    )

    response, calls = _call(client, settings, True)

    assert response.status_code == 200
    assert calls == 1
    db_session.refresh(sess)
    assert sess.last_central_attempt_at is None
    assert sess.last_central_check_at is not None


def test_inactive_status_revokes_immediately_within_grace_window(db_session):  # noqa: F811
    settings = _sso_settings(
        mysuka_status_url="https://mysuka.web.id/api/sso/status",
        session_central_retry_seconds=60,
        session_central_grace_seconds=900,
    )
    client, sess = _setup(db_session, settings, last_check_age_minutes=5)

    response, calls = _call(client, settings, False)

    assert response.status_code == 401
    assert calls == 1
    db_session.refresh(sess)
    assert sess.revoked_at is not None
