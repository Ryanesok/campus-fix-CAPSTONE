# backend/tests/test_startup_preload.py
"""The model is preloaded at startup when enabled; a failed preload must not
stop the server; when disabled nothing is loaded. The real model is never loaded."""
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import main as main_module
from app.core.config import Settings
from app.main import app


def _settings(preload: bool) -> Settings:
    return Settings(_env_file=None, preload_model=preload)


def test_preload_enabled_loads_model_once_at_startup():
    with patch.object(main_module, "settings", _settings(True)), patch(
        "app.ai.loader.get_model"
    ) as get_model:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
    get_model.assert_called_once()


def test_preload_failure_does_not_stop_server():
    with patch.object(main_module, "settings", _settings(True)), patch(
        "app.ai.loader.get_model", side_effect=RuntimeError("model missing")
    ) as get_model:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
    get_model.assert_called_once()


def test_preload_disabled_does_not_load_model():
    with patch.object(main_module, "settings", _settings(False)), patch(
        "app.ai.loader.get_model"
    ) as get_model:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
    get_model.assert_not_called()


def test_preload_defaults_to_enabled():
    assert Settings(_env_file=None).preload_model is True
