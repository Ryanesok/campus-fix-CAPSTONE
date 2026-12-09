# backend/tests/test_sso_widget.py
import time
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.routes import sso as sso_route
from app.db.session import get_db
from app.main import app
from app.models import Profile, UserRole
from app.models.report import FacilityCategory, Report, ReportStatus
from tests.test_sso import (  # noqa: F401 (fixtures)
    _reset_caches,
    _sign_jwt,
    _sso_settings,
    _test_jwks,
    db_session,
)

URL = "/campusfix/api/widget/summary"


def _token(sub, **overrides) -> str:
    now = int(time.time())
    claims = {
        "iss": "https://mysuka.web.id",
        "aud": "campusfix",
        "service_id": "campusfix",
        "typ": "mysuka_widget",
        "sub": str(sub),
        "iat": now,
        "exp": now + 60,
        "profile": {"status": "active"},
    }
    claims.update(overrides)
    return _sign_jwt(claims)


def _add_user(db, location, statuses):
    profile = Profile(id=uuid4(), role=UserRole.REPORTER, mysuka_user_id=uuid4())
    db.add(profile)
    for report_status in statuses:
        db.add(
            Report(
                reporter_id=profile.id,
                photo_path="x.jpg",
                location=location,
                description="rusak",
                final_category=FacilityCategory.AC,
                status=report_status,
            )
        )
    db.commit()
    return profile


def _get(db, token):
    app.dependency_overrides[get_db] = lambda: db
    jwks = SimpleNamespace(status_code=200, json=_test_jwks, raise_for_status=lambda: None)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with patch.object(sso_route, "get_settings", return_value=_sso_settings()), patch(
        "app.services.sso.httpx.Client"
    ) as http:
        http.return_value.__enter__.return_value.get.return_value = jwks
        return TestClient(app).get(URL, headers=headers)


def test_widget_returns_only_own_reports_and_token_is_reusable(db_session):
    mine = _add_user(
        db_session,
        "Ruang A",
        [ReportStatus.PENDING, ReportStatus.ACCEPTED, ReportStatus.COMPLETED],
    )
    _add_user(db_session, "Ruang B", [ReportStatus.PENDING])
    token = _token(mine.mysuka_user_id)

    first = _get(db_session, token)
    assert first.status_code == 200
    data = first.json()["data"]
    assert data["active_count"] == 2
    assert len(data["recent_items"]) == 3
    assert all("Ruang A" in item["title"] for item in data["recent_items"])
    assert data["action_url"] == "/campusfix/dashboard"
    assert _get(db_session, token).status_code == 200


def test_widget_unknown_or_inactive_user_gets_nothing(db_session):
    inactive = _add_user(db_session, "Ruang A", [ReportStatus.PENDING])
    inactive.is_active = False
    db_session.commit()

    for sub in (uuid4(), inactive.mysuka_user_id):
        data = _get(db_session, _token(sub)).json()["data"]
        assert data["active_count"] == 0
        assert data["recent_items"] == []


def test_widget_returns_at_most_ten_recent_items(db_session):
    mine = _add_user(db_session, "Ruang A", [ReportStatus.PENDING] * 12)

    data = _get(db_session, _token(mine.mysuka_user_id)).json()["data"]

    assert data["active_count"] == 12
    assert len(data["recent_items"]) == 10


def test_widget_returns_503_when_sso_is_disabled(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    disabled = _sso_settings(sso_enabled=False)
    with patch.object(sso_route, "get_settings", return_value=disabled):
        response = TestClient(app).get(URL, headers={"Authorization": "Bearer x"})

    assert response.status_code == 503


def test_widget_rejects_missing_and_invalid_tokens(db_session):
    now = int(time.time())
    bad_tokens = [
        None,
        "not-a-jwt",
        _token(uuid4(), typ="mysuka_sso"),
        _token(uuid4(), aud="siska"),
        _token(uuid4(), service_id="siska"),
        _token(uuid4(), iss="https://evil.example"),
        _token(uuid4(), iat=now - 200, exp=now - 140),
        _token(uuid4(), exp=now + 600),
        _token(uuid4(), profile={"status": "inactive"}),
        _token("not-a-uuid"),
    ]
    for token in bad_tokens:
        assert _get(db_session, token).status_code == 401
