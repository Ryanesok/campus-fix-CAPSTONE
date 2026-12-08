# backend/tests/test_sso_route_aliases.py
from app.main import app


def test_portal_sso_paths_are_registered():
    paths = app.openapi()["paths"]

    assert "get" in paths["/campusfix/sso-start"]
    assert "get" in paths["/campusfix/sso/login"]
    assert "post" in paths["/campusfix/api/backchannel-logout"]
    assert "post" in paths["/campusfix/sso/backchannel-logout"]
