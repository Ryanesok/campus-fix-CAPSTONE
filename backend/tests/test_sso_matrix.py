"""Request-level regressions filling gaps in the SSO acceptance matrix."""
import io
import logging
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.requests import Request
from sqlalchemy import select

from app.api.routes import auth as auth_route
from app.api.routes import reports as reports_route
from app.api.routes import sso as sso_route
from app.api.routes import stats as stats_route
from app.core.auth import CurrentUser, get_current_user
from app.core import auth as core_auth
from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.core.session import create_user_session
from app.db.session import get_db
from app.main import app
from app.models import (
    FacilityCategory,
    Profile,
    Report,
    ReportStatus,
    UserRole,
    UserSession,
)
from app.models.sso import SsoTransaction
from app.services.sso import jwks_client
from tests.test_sso import _TEST_KID, _sso_settings, _test_jwks, db_session  # noqa: F401


@pytest.fixture(autouse=True)
def _reset_application_state():
    yield
    app.dependency_overrides.clear()
    jwks_client.clear()
    rate_limiter.reset()


def _client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    return TestClient(app)


def _profile(db_session, *, role=UserRole.REPORTER, auth_source="local"):
    profile = Profile(
        id=uuid4(),
        full_name="Test user",
        role=role,
        email="test.user@example.test",
        auth_source=auth_source,
    )
    db_session.add(profile)
    db_session.commit()
    return profile


def _make_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), color="blue").save(buffer, format="PNG")
    return buffer.getvalue()


def _launch_sso(client, db_session, settings):
    with patch.object(sso_route, "get_settings", return_value=settings):
        response = client.get("/campusfix/sso/login", follow_redirects=False)
    assert response.status_code == 302
    transaction = db_session.scalar(select(SsoTransaction).order_by(SsoTransaction.created_at.desc()))
    assert transaction is not None
    return transaction


def _callback_context(db_session, suffix):
    browser_token = f"private-browser-cookie-{suffix}"
    transaction = SsoTransaction(
        state=f"private-state-{suffix}",
        code_verifier=f"private-code-verifier-{suffix}",
        browser_token_hash=sso_route._hash_browser_token(browser_token),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    db_session.add(transaction)
    db_session.commit()
    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "server": ("testserver", 443),
            "client": ("127.0.0.1", 12345),
            "scheme": "https",
            "method": "GET",
            "root_path": "",
            "path": "/campusfix/sso-callback",
            "raw_path": b"/campusfix/sso-callback",
            "query_string": b"",
            "headers": [
                (b"cookie", f"{sso_route.SSO_TX_COOKIE}={browser_token}".encode())
            ],
        }
    )
    return transaction, request


@pytest.mark.parametrize(
    ("error_code", "error_status", "case"),
    [
        ("invalid_client", 401, "wrong client or secret"),
        ("invalid_grant", 400, "reused authorization code"),
        ("invalid_grant", 400, "expired authorization code"),
        ("invalid_request", 400, "unregistered redirect URI"),
    ],
)
def test_callback_exchange_errors_are_generic_and_do_not_create_session(
    db_session, error_code, error_status, case
):
    settings = _sso_settings()
    client = _client(db_session)
    transaction = _launch_sso(client, db_session, settings)
    authorization_code = f"private-code-{case.replace(' ', '-')}"
    exchange_response = SimpleNamespace(
        status_code=error_status,
        json=lambda: {"error": error_code, "error_description": "private provider detail"},
    )

    with patch.object(sso_route, "get_settings", return_value=settings), patch(
        "app.services.sso.httpx.Client"
    ) as mock_http:
        mock_http.return_value.__enter__.return_value.post.return_value = exchange_response
        response = client.get(
            f"/campusfix/sso-callback?code={authorization_code}&state={transaction.state}",
            follow_redirects=False,
        )

    assert response.status_code in {400, 403, 429, 502}
    assert "Autentikasi My-SUKA Gagal" in response.text
    assert "private provider detail" not in response.text
    assert "test.user@example.test" not in response.text
    assert settings.session_cookie_name not in client.cookies
    assert settings.session_cookie_name not in response.headers.get("set-cookie", "")
    assert db_session.scalar(select(UserSession)) is None
    assert db_session.scalar(select(Profile)) is None
    payload = mock_http.return_value.__enter__.return_value.post.call_args.kwargs["json"]
    assert payload["client_id"] == settings.mysuka_client_id
    assert payload["client_secret"] == settings.mysuka_client_secret


@pytest.mark.parametrize("expiry_kind", ["idle", "absolute"])
def test_expired_idle_or_absolute_session_is_unauthorized(db_session, expiry_kind):
    settings = _sso_settings(session_idle_minutes=30, session_absolute_hours=8)
    profile = _profile(db_session)
    raw_token, session_row = create_user_session(
        db_session,
        profile_id=profile.id,
        auth_source="local",
        settings=settings,
    )
    now = datetime.now(timezone.utc)
    if expiry_kind == "idle":
        session_row.last_activity_at = now - timedelta(minutes=31)
        session_row.expires_at = now - timedelta(seconds=1)
        session_row.absolute_expires_at = now + timedelta(hours=1)
    else:
        session_row.expires_at = now + timedelta(hours=1)
        session_row.absolute_expires_at = now - timedelta(seconds=1)
    db_session.commit()

    client = _client(db_session)
    client.cookies.set(settings.session_cookie_name, raw_token)
    with patch.object(core_auth, "get_settings", return_value=settings):
        response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_auth_me_polling_does_not_extend_idle_expiry_but_report_list_does(db_session):
    settings = _sso_settings()
    profile = _profile(db_session)
    raw_token, session_row = create_user_session(
        db_session,
        profile_id=profile.id,
        auth_source="local",
        settings=settings,
    )
    client = _client(db_session)
    client.cookies.set(settings.session_cookie_name, raw_token)

    with patch.object(core_auth, "get_settings", return_value=settings), patch.object(
        auth_route, "get_settings", return_value=settings
    ):
        before = session_row.last_activity_at
        assert client.get("/api/auth/me").status_code == 200
        db_session.refresh(session_row)
        assert session_row.last_activity_at == before

        assert client.get("/api/reports/me").status_code == 200
        db_session.refresh(session_row)
        assert session_row.last_activity_at > before


def test_client_auth_source_is_ignored_for_login_and_report_requests(db_session):
    settings = _sso_settings(local_login_allowed_emails="operator@example.test")
    profile = _profile(db_session)
    fake_supabase = SimpleNamespace(
        auth=SimpleNamespace(
            sign_in_with_password=lambda payload: SimpleNamespace(
                user=SimpleNamespace(id=str(profile.id)),
                session=SimpleNamespace(access_token="local-access-token"),
            )
        )
    )
    client = _client(db_session)

    with patch.object(auth_route, "get_settings", return_value=settings), patch.object(
        auth_route, "get_supabase_auth_client", return_value=fake_supabase
    ), patch.object(core_auth, "get_settings", return_value=settings):
        login = client.post(
            "/api/auth/login?auth_source=mysuka",
            json={
                "email": "operator@example.test",
                "password": "valid-password",
                "auth_source": "mysuka",
            },
            headers={"X-Auth-Source": "mysuka"},
        )
        assert login.status_code == 200
        csrf = client.cookies.get(settings.csrf_cookie_name)
        assert csrf

        with patch.object(reports_route, "get_settings", return_value=settings), patch.object(
            reports_route, "upload_report_photo"
        ), patch.object(reports_route, "get_report_photo_url", return_value=None):
            report_response = client.post(
                "/api/reports?auth_source=mysuka",
                data={
                    "location": "Gedung A",
                    "description": "AC rusak",
                    "category": "AC",
                    "auth_source": "mysuka",
                },
                files={"photo": ("report.png", _make_png(), "image/png")},
                headers={"X-Auth-Source": "mysuka", "X-CSRF-Token": csrf},
            )

    assert report_response.status_code == 201
    db_session.refresh(profile)
    stored_session = db_session.scalar(select(UserSession))
    stored_report = db_session.scalar(select(Report))
    assert profile.auth_source == "local"
    assert stored_session.auth_source == "local"
    assert stored_report.reporter_id == profile.id


def test_error_path_logs_never_include_sso_secrets_or_cookie_values(db_session, caplog):
    caplog.set_level(logging.DEBUG)
    settings = _sso_settings()
    profile = _profile(db_session)
    raw_session_cookie, _ = create_user_session(
        db_session,
        profile_id=profile.id,
        auth_source="local",
        settings=settings,
    )
    first_tx, first_request = _callback_context(db_session, "failed-exchange")
    bad_state_code = "private-code-for-bad-state"
    now_ts = int(time.time())
    wrong_signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    bad_handoff_jwt = jwt.encode(
        {
            "iss": settings.mysuka_issuer,
            "aud": settings.mysuka_client_id,
            "sub": str(uuid4()),
            "iat": now_ts,
            "exp": now_ts + 60,
            "jti": str(uuid4()),
            "typ": "mysuka_sso",
            "service_id": settings.mysuka_client_id,
            "profile": {"status": "active"},
        },
        wrong_signing_key,
        algorithm="RS256",
        headers={"kid": _TEST_KID},
    )
    bad_logout_jwt = jwt.encode(
        {
            "iss": settings.mysuka_issuer,
            "aud": settings.mysuka_client_id,
            "sub": str(uuid4()),
            "iat": now_ts,
            "exp": now_ts + 60,
            "jti": str(uuid4()),
            "typ": "mysuka_backchannel_logout",
        },
        wrong_signing_key,
        algorithm="RS256",
        headers={"kid": _TEST_KID},
    )

    with patch.object(sso_route, "get_settings", return_value=settings), patch(
        "app.services.sso.httpx.Client"
    ) as mock_http:
        mock_http.return_value.__enter__.return_value.get.return_value = SimpleNamespace(
            status_code=200,
            json=_test_jwks,
            raise_for_status=lambda: None,
        )
        bad_state = sso_route.sso_callback(
            first_request,
            code=bad_state_code,
            state="wrong-private-state",
            db=db_session,
        )
        assert bad_state.status_code == 400

        failed_exchange_code = "private-code-for-failed-exchange"
        mock_http.return_value.__enter__.return_value.post.return_value = SimpleNamespace(
            status_code=400, json=lambda: {"error": "invalid_grant"}
        )
        failed_exchange = sso_route.sso_callback(
            first_request,
            code=failed_exchange_code,
            state=first_tx.state,
            db=db_session,
        )
        assert failed_exchange.status_code == 400

        handoff_tx, handoff_request = _callback_context(db_session, "bad-handoff")
        mock_http.return_value.__enter__.return_value.post.return_value = SimpleNamespace(
            status_code=200, json=lambda: {"access_token": bad_handoff_jwt}
        )
        failed_handoff = sso_route.sso_callback(
            handoff_request,
            code="private-code-for-handoff",
            state=handoff_tx.state,
            db=db_session,
        )
        assert failed_handoff.status_code == 401

        logout_request = Request(
            {
                "type": "http",
                "asgi": {"version": "3.0", "spec_version": "2.3"},
                "http_version": "1.1",
                "server": ("testserver", 443),
                "client": ("127.0.0.1", 12345),
                "scheme": "https",
                "method": "POST",
                "root_path": "",
                "path": "/campusfix/sso/backchannel-logout",
                "raw_path": b"/campusfix/sso/backchannel-logout",
                "query_string": b"",
                "headers": [],
            }
        )
        with patch.object(sso_route, "get_settings", return_value=settings):
            with pytest.raises(HTTPException) as bad_logout:
                sso_route.sso_backchannel_logout(
                    logout_request,
                    payload={"logout_token": bad_logout_jwt},
                    db=db_session,
                )
        assert getattr(bad_logout.value, "status_code", None) == 401

    sensitive_values = (
        bad_state_code,
        first_tx.code_verifier,
        failed_exchange_code,
        handoff_tx.code_verifier,
        "private-code-for-handoff",
        bad_handoff_jwt,
        bad_logout_jwt,
        settings.mysuka_client_secret,
        raw_session_cookie,
    )
    for sensitive_value in sensitive_values:
        assert sensitive_value not in caplog.text


def test_report_admin_acceptance_reporter_status_and_stats_work(db_session):
    reporter = _profile(db_session, role=UserRole.REPORTER)
    admin = _profile(db_session, role=UserRole.ADMIN)
    current_user = CurrentUser(id=reporter.id, role=UserRole.REPORTER)
    app.dependency_overrides[get_current_user] = lambda: current_user
    client = _client(db_session)

    with patch.object(reports_route, "upload_report_photo"), patch.object(
        reports_route, "get_report_photo_url", return_value=None
    ):
        created = client.post(
            "/api/reports",
            data={
                "location": "Gedung A",
                "description": "AC rusak",
                "category": "AC",
            },
            files={"photo": ("report.png", _make_png(), "image/png")},
        )
        assert created.status_code == 201
        report_id = created.json()["id"]

        current_user = CurrentUser(id=admin.id, role=UserRole.ADMIN)
        accepted = client.patch(
            f"/api/admin/reports/{report_id}/status",
            json={"status": "accepted"},
        )
        assert accepted.status_code == 200

        current_user = CurrentUser(id=reporter.id, role=UserRole.REPORTER)
        reporter_reports = client.get("/api/reports/me")
        assert reporter_reports.status_code == 200
        assert reporter_reports.json()[0]["status"] == ReportStatus.ACCEPTED.value

    current_user = CurrentUser(id=admin.id, role=UserRole.ADMIN)
    with patch.object(stats_route, "_now_wib", return_value=datetime.now(stats_route.WIB)):
        stats = client.get(
            "/api/admin/stats/summary",
            params={"month": datetime.now(stats_route.WIB).strftime("%Y-%m")},
        )
    assert stats.status_code == 200
    assert stats.json()["totals"]["in_progress"] == 1
    assert stats.json()["by_category"][0]["category"] == FacilityCategory.AC.value
