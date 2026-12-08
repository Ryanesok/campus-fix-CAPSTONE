# backend/tests/test_activity_throttle.py
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.services import sso as sso_service
from app.services.sso import report_meaningful_activity
from tests.test_sso import _sso_settings

ACTIVITY_URL = "https://mysuka.web.id/api/sso/session/activity"


@pytest.fixture(autouse=True)
def _clear_throttle():
    sso_service._activity_last_sent.clear()
    yield
    sso_service._activity_last_sent.clear()


def _session(sid="sid-1", auth_source="mysuka"):
    return SimpleNamespace(auth_source=auth_source, mysuka_sub=uuid4(), mysuka_sid=sid)


def _report(session_row, settings=None):
    settings = settings or _sso_settings(mysuka_activity_url=ACTIVITY_URL)
    with patch("app.services.sso.httpx.Client") as http:
        report_meaningful_activity(session_row, "create_report", settings)
        return http.return_value.__enter__.return_value.post


def test_activity_payload_has_only_the_agreed_fields():
    session_row = _session()
    post = _report(session_row)

    post.assert_called_once()
    url = post.call_args.args[0]
    payload = post.call_args.kwargs["json"]
    assert url == ACTIVITY_URL
    assert set(payload) == {"client_id", "client_secret", "sid", "sub"}
    assert payload["sid"] == "sid-1"
    assert payload["sub"] == str(session_row.mysuka_sub)


def test_activity_skips_sessions_without_sid():
    for sid in (None, ""):
        assert not _report(_session(sid=sid)).called


def test_activity_is_throttled_per_sid():
    first = _session(sid="sid-a")
    assert _report(first).call_count == 1
    assert _report(first).call_count == 0
    assert _report(_session(sid="sid-b")).call_count == 1


def test_activity_is_sent_again_after_the_interval():
    session_row = _session()
    assert _report(session_row).call_count == 1
    sso_service._activity_last_sent["sid-1"] -= 61
    assert _report(session_row).call_count == 1


def test_activity_ignores_local_sessions_and_missing_url():
    assert not _report(_session(auth_source="local")).called
    assert not _report(_session(), _sso_settings(mysuka_activity_url="")).called
