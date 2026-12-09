# backend/tests/test_startup_sso_checks.py
import logging
from unittest.mock import patch

import pytest

from app.main import validate_startup_security
from tests.test_sso import _sso_settings


def test_http_url_refused_in_production():
    settings = _sso_settings(mysuka_jwks_url="http://mysuka.web.id/.well-known/jwks.json")
    with patch("app.main.get_settings", return_value=settings):
        with pytest.raises(RuntimeError, match="https"):
            validate_startup_security()


def test_http_url_allowed_in_development():
    settings = _sso_settings(
        app_env="development",
        mysuka_jwks_url="http://localhost:9000/.well-known/jwks.json",
    )
    with patch("app.main.get_settings", return_value=settings):
        validate_startup_security()


def test_missing_status_and_activity_urls_log_warning(caplog):
    settings = _sso_settings()
    with patch("app.main.get_settings", return_value=settings), caplog.at_level(
        logging.WARNING, logger="app.main"
    ):
        validate_startup_security()
    messages = " ".join(r.getMessage() for r in caplog.records)
    assert "MYSUKA_STATUS_URL" in messages
    assert "MYSUKA_ACTIVITY_URL" in messages


def test_http_status_url_refused_in_production():
    settings = _sso_settings(mysuka_status_url="http://mysuka.web.id/api/sso/status")
    with patch("app.main.get_settings", return_value=settings):
        with pytest.raises(RuntimeError, match="MYSUKA_STATUS_URL"):
            validate_startup_security()
