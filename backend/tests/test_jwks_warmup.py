# backend/tests/test_jwks_warmup.py
import asyncio
from unittest.mock import patch

import pytest

from app import main as app_main
from app.services import sso as sso_service
from app.services.sso import JwksClient, SsoError
from tests.test_sso import _sso_settings


@pytest.fixture(autouse=True)
def _clean_jwks_cache():
    sso_service.jwks_client.clear()
    yield
    sso_service.jwks_client.clear()


def test_warm_fills_cache_so_first_lookup_needs_no_fetch():
    client = JwksClient()
    url = "https://mysuka.web.id/.well-known/jwks.json"
    fake_key = object()

    with patch.object(client, "_fetch_keys", return_value={"kid-1": fake_key}) as fetch:
        assert client.warm(url) == 1
        assert fetch.call_count == 1
        # Cache is warm: a lookup for a known kid must not fetch again.
        assert client.get_signing_key(url, "kid-1") is fake_key
        assert fetch.call_count == 1


def test_warm_raises_when_my_suka_unreachable_and_leaves_cache_empty():
    client = JwksClient()
    url = "https://mysuka.web.id/.well-known/jwks.json"

    with patch.object(client, "_fetch_keys", side_effect=SsoError("down", 503)):
        with pytest.raises(SsoError):
            client.warm(url)
    assert client._keys == {}


def test_startup_warmup_skipped_when_sso_disabled():
    settings = _sso_settings(sso_enabled=False)
    with patch("app.main.get_settings", return_value=settings), patch.object(
        sso_service.jwks_client, "warm"
    ) as warm:
        app_main._warm_jwks()
    warm.assert_not_called()


def test_startup_warmup_loads_keys_when_sso_enabled():
    settings = _sso_settings()
    with patch("app.main.get_settings", return_value=settings), patch.object(
        sso_service.jwks_client, "warm", return_value=2
    ) as warm:
        app_main._warm_jwks()
    warm.assert_called_once_with(settings.mysuka_jwks_url)


def test_lifespan_survives_failed_warmup():
    settings = _sso_settings(preload_model=False)

    async def run():
        async with app_main.lifespan(app_main.app):
            return True

    with patch("app.main.get_settings", return_value=settings), patch.object(
        app_main, "settings", settings
    ), patch.object(
        sso_service.jwks_client, "warm", side_effect=SsoError("down", 503)
    ):
        assert asyncio.run(run()) is True
