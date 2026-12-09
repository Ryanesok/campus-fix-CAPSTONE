# backend/tests/test_auth_error_leak.py
"""In production, an unreachable Supabase must produce a generic 503 that does
not leak the underlying error text. No network, no real database."""
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routes import auth as auth_module
from app.api.routes.auth import AUTH_UNREACHABLE_MESSAGE
from app.core.config import Settings
from app.db.session import get_db
from app.main import app

client = TestClient(app)

SECRET_DETAIL = "getaddrinfo failed for internal-host.supabase.example:5432"


class FakeDB:
    def get(self, model, key):
        return None

    def close(self):
        pass


@pytest.fixture(autouse=True)
def _fake_db():
    app.dependency_overrides[get_db] = lambda: FakeDB()
    yield
    app.dependency_overrides.clear()


def _production():
    return patch.object(
        auth_module,
        "get_settings",
        return_value=Settings(
            _env_file=None,
            app_env="production",
            local_login_allowed_emails="user@kampus.ac.id,admin@kampus.ac.id",
            disable_public_register=False,
        ),
    )


def test_login_unreachable_returns_generic_503_without_leak():
    with _production(), patch.object(auth_module, "get_supabase_auth_client") as sb:
        sb.return_value.auth.sign_in_with_password.side_effect = httpx.ConnectError(SECRET_DETAIL)
        r = client.post(
            "/api/auth/login",
            json={"email": "user@kampus.ac.id", "password": "password123"},
        )
    assert r.status_code == 503
    body = r.json()
    assert body["message"] == AUTH_UNREACHABLE_MESSAGE
    assert body["detail"] == AUTH_UNREACHABLE_MESSAGE
    assert "internal-host" not in r.text and "getaddrinfo" not in r.text


def test_register_unreachable_returns_generic_503_without_leak():
    with _production(), patch.object(auth_module, "get_supabase_auth_client") as sb:
        sb.return_value.auth.sign_up.side_effect = httpx.ConnectError(SECRET_DETAIL)
        r = client.post(
            "/api/auth/register",
            json={
                "email": "user@kampus.ac.id",
                "password": "password123",
                "nama": "Budi",
            },
        )
    assert r.status_code == 503
    body = r.json()
    assert body["message"] == AUTH_UNREACHABLE_MESSAGE
    assert body["detail"] == AUTH_UNREACHABLE_MESSAGE
    assert "internal-host" not in r.text and "getaddrinfo" not in r.text


def test_login_unreachable_does_not_issue_dev_token_in_production():
    with _production(), patch.object(auth_module, "get_supabase_auth_client") as sb:
        sb.return_value.auth.sign_in_with_password.side_effect = httpx.ConnectError(SECRET_DETAIL)
        r = client.post(
            "/api/auth/login",
            json={"email": "admin@kampus.ac.id", "password": "password123"},
        )
    assert r.status_code == 503
    assert "token" not in r.json()
