# backend/tests/test_sso_alias_requests.py
import time
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.routes import sso as sso_route
from app.db.session import get_db
from app.main import app
from app.models.sso import SsoTransaction
from tests.test_sso import (  # noqa: F401 (fixtures)
    _reset_caches,
    _sign_jwt,
    _sso_settings,
    _test_jwks,
    db_session,
)


def test_sso_start_alias_redirects_to_portal_and_stores_transaction(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    with patch.object(sso_route, "get_settings", return_value=_sso_settings()):
        response = TestClient(app).get("/campusfix/sso-start", follow_redirects=False)

    assert response.status_code == 302
    assert "app=campusfix" in response.headers["location"]
    assert db_session.scalar(select(SsoTransaction)) is not None


def test_api_backchannel_logout_alias_accepts_signed_token(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    now = int(time.time())
    logout_jwt = _sign_jwt(
        {
            "iss": "https://mysuka.web.id",
            "aud": "campusfix",
            "sub": str(uuid4()),
            "sid": "central-sid-alias",
            "iat": now,
            "exp": now + 60,
            "jti": str(uuid4()),
            "typ": "mysuka_backchannel_logout",
        }
    )
    jwks = SimpleNamespace(status_code=200, json=_test_jwks, raise_for_status=lambda: None)
    with patch.object(sso_route, "get_settings", return_value=_sso_settings()), patch(
        "app.services.sso.httpx.Client"
    ) as http:
        http.return_value.__enter__.return_value.get.return_value = jwks
        client = TestClient(app)
        first = client.post(
            "/campusfix/api/backchannel-logout", json={"logout_token": logout_jwt}
        )
        second = client.post(
            "/campusfix/api/backchannel-logout", json={"logout_token": logout_jwt}
        )
        invalid = client.post(
            "/campusfix/api/backchannel-logout", json={"logout_token": "not-a-jwt"}
        )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["idempotent"] is True
    assert invalid.status_code == 401
