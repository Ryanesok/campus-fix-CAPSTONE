# backend/tests/test_security_hardening.py
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError

from app.api.routes import auth as auth_route
from app.core import auth as core_auth
from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.db.session import get_db
from app.main import app, validate_startup_security
from app.models import UserRole
from app.schemas.report import validate_report_text

client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


class _RaisingDB:
    def get(self, model, key):
        raise RuntimeError("db down")

    def close(self):
        pass


class _EmptyDB:
    def get(self, model, key):
        return None

    def close(self):
        pass


def _dev_settings():
    return Settings(
        _env_file=None,
        app_env="development",
        allow_dev_auth=True,
        local_login_allowed_emails="dev-admin@campusfix.local",
    )


def test_dev_token_substring_admin_is_rejected():
    with patch.object(core_auth, "get_settings", return_value=_dev_settings()), patch.object(
        core_auth, "get_supabase_auth_client"
    ) as sb:
        sb.return_value.auth.get_user.side_effect = AuthApiError("invalid", 401, "bad_jwt")
        r = client.get("/api/auth/me", headers={"Authorization": "Bearer dev-mock-token-evil-admin"})
    assert r.status_code == 401


def test_explicit_dev_tokens_work_only_in_dev():
    with patch.object(core_auth, "get_settings", return_value=_dev_settings()):
        r_admin = client.get("/api/auth/me", headers={"Authorization": "Bearer dev-admin-token"})
        r_rep = client.get("/api/auth/me", headers={"Authorization": "Bearer dev-reporter-token"})
    assert r_admin.status_code == 200
    assert r_admin.json()["role"] == "admin"
    assert r_rep.status_code == 200
    assert r_rep.json()["role"] == "reporter"


def test_get_current_user_does_not_fail_open_on_db_error_even_in_dev():
    app.dependency_overrides[get_db] = lambda: _RaisingDB()
    try:
        with patch.object(core_auth, "get_settings", return_value=_dev_settings()), patch.object(
            core_auth, "get_supabase_auth_client"
        ) as sb:
            sb.return_value.auth.get_user.return_value = SimpleNamespace(
                user=SimpleNamespace(id=str(uuid4()))
            )
            r = client.get("/api/auth/me", headers={"Authorization": "Bearer real-jwt"})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 503


def test_get_current_user_does_not_fail_open_on_supabase_outage_even_in_dev():
    with patch.object(core_auth, "get_settings", return_value=_dev_settings()), patch.object(
        core_auth, "get_supabase_auth_client"
    ) as sb:
        sb.return_value.auth.get_user.side_effect = httpx.ConnectError("down")
        r = client.get("/api/auth/me", headers={"Authorization": "Bearer real-jwt"})
    assert r.status_code == 503


def test_login_does_not_return_dev_token_when_session_is_none():
    app.dependency_overrides[get_db] = lambda: _EmptyDB()
    try:
        with patch.object(auth_route, "get_settings", return_value=_dev_settings()), patch.object(
            auth_route, "get_supabase_auth_client"
        ) as sb:
            sb.return_value.auth.sign_in_with_password.return_value = SimpleNamespace(
                user=SimpleNamespace(id=str(uuid4())),
                session=None,
            )
            r = client.post(
                "/api/auth/login",
                json={"email": "dev-admin@campusfix.local", "password": "password123"},
            )
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 502
    assert "token" not in r.json()


def test_login_does_not_guess_admin_on_db_error():
    app.dependency_overrides[get_db] = lambda: _RaisingDB()
    try:
        with patch.object(auth_route, "get_settings", return_value=_dev_settings()), patch.object(
            auth_route, "get_supabase_auth_client"
        ) as sb:
            sb.return_value.auth.sign_in_with_password.return_value = SimpleNamespace(
                user=SimpleNamespace(id=str(uuid4())),
                session=SimpleNamespace(access_token="sb-jwt"),
            )
            r = client.post(
                "/api/auth/login",
                json={"email": "dev-admin@campusfix.local", "password": "password123"},
            )
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 503


def test_login_auth_error_does_not_leak_supabase_message():
    settings = Settings(
        _env_file=None,
        local_login_allowed_emails="user@kampus.ac.id",
    )
    with patch.object(auth_route, "get_settings", return_value=settings), patch.object(
        auth_route, "get_supabase_auth_client"
    ) as sb:
        sb.return_value.auth.sign_in_with_password.side_effect = AuthApiError(
            "secret internal supabase reason", 400, "invalid_grant"
        )
        r = client.post(
            "/api/auth/login",
            json={"email": "user@kampus.ac.id", "password": "wrong"},
        )
    assert r.status_code == 400
    assert "secret internal supabase reason" not in r.text


def test_startup_guard_rejects_dev_auth_in_production():
    prod_with_dev = Settings(_env_file=None, app_env="production", allow_dev_auth=True)
    with patch("app.main.get_settings", return_value=prod_with_dev):
        with pytest.raises(RuntimeError):
            validate_startup_security()


def test_validate_report_text_rejects_html_tags():
    with pytest.raises(ValueError):
        validate_report_text("<img src=x onerror=alert(1)>", "Lokasi", 255)
    with pytest.raises(ValueError):
        validate_report_text("Rusak <script>alert(1)</script>", "Deskripsi", 5000)
    assert validate_report_text("Suhu AC > 26C", "Deskripsi", 5000) == "Suhu AC > 26C"


def test_empty_local_login_allowlist_denies_password_login():
    app.dependency_overrides[get_db] = lambda: _EmptyDB()
    try:
        settings = Settings(_env_file=None, local_login_allowed_emails="")
        with patch.object(auth_route, "get_settings", return_value=settings), patch.object(
            auth_route, "get_supabase_auth_client"
        ) as supabase:
            response = client.post(
                "/api/auth/login",
                json={"email": "user@kampus.ac.id", "password": "password123"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403
    supabase.return_value.auth.sign_in_with_password.assert_not_called()


def test_public_registration_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("DISABLE_PUBLIC_REGISTER", raising=False)
    settings = Settings(_env_file=None)
    assert settings.disable_public_register is True

    with patch.object(auth_route, "get_settings", return_value=settings):
        response = client.post(
            "/api/auth/register",
            json={
                "email": "user@kampus.ac.id",
                "password": "password123",
                "nama": "User",
            },
        )

    assert response.status_code == 410


def test_security_headers_and_rate_limit():
    settings = Settings(
        _env_file=None,
        local_login_allowed_emails="user@kampus.ac.id",
    )
    with patch.object(auth_route, "get_settings", return_value=settings), patch.object(
        auth_route, "get_supabase_auth_client"
    ) as sb:
        sb.return_value.auth.sign_in_with_password.side_effect = AuthApiError("bad", 400, "bad")
        for _ in range(15):
            resp = client.post(
                "/api/auth/login",
                json={"email": "user@kampus.ac.id", "password": "wrong"},
            )
            assert resp.status_code == 400
            assert resp.headers.get("X-Content-Type-Options") == "nosniff"
            assert resp.headers.get("X-Frame-Options") == "DENY"
        limited = client.post(
            "/api/auth/login",
            json={"email": "user@kampus.ac.id", "password": "wrong"},
        )
    assert limited.status_code == 429
