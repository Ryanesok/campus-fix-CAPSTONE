# backend/tests/test_central_status_responses.py
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.services.sso import check_central_session_status
from tests.test_sso import _sso_settings


@pytest.mark.parametrize(
    ("status_code", "body", "expected"),
    [
        (200, {"active": True}, True),
        (200, {"active": False}, False),
        (401, {}, False),
        (403, {}, False),
        (429, {}, None),
        (500, {}, None),
        (503, {}, None),
    ],
)
def test_central_status_response_mapping(status_code, body, expected):
    settings = _sso_settings(mysuka_status_url="https://mysuka.web.id/api/sso/session/check")
    session_row = SimpleNamespace(auth_source="mysuka", mysuka_sub=uuid4(), mysuka_sid="sid-1")
    response = SimpleNamespace(status_code=status_code, json=lambda: body)

    with patch("app.services.sso.httpx.Client") as http:
        http.return_value.__enter__.return_value.post.return_value = response
        assert check_central_session_status(session_row, settings) is expected
