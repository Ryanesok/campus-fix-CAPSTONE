# backend/tests/test_small_backend_fixes.py
"""Class names from the bundle, softmax warning, shared image helper with
content-type check, and /health/ready. No real model, no real database."""
import io
import json
import logging
from unittest.mock import patch
from uuid import uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.ai import classifier as classifier_module
from app.ai.classifier import FACILITY_CLASS_NAMES, TfGraphModelClassifier, load_class_names
from app.api.routes import health as health_module
from app.core.auth import CurrentUser, get_current_user
from app.core.images import detect_image_type, is_allowed_image
from app.db.session import get_db
from app.main import app
from app.models import UserRole

client = TestClient(app)


def _img(fmt: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color="red").save(buf, format=fmt)
    return buf.getvalue()


JPEG, PNG, WEBP = _img("JPEG"), _img("PNG"), _img("WEBP")


@pytest.fixture(autouse=True)
def _clean():
    yield
    app.dependency_overrides.clear()


# ---------- class names ----------


def test_class_names_match_bundle_order():
    assert FACILITY_CLASS_NAMES == ("AC", "Kursi", "Lampu", "Proyektor")


def test_load_class_names_reads_custom_file(tmp_path):
    path = tmp_path / "names.json"
    path.write_text(json.dumps(["A", "B"]), encoding="utf-8")
    assert load_class_names(str(path)) == ("A", "B")


@pytest.mark.parametrize("content", ["not json", "[]", '["ok", 1]', '{"a": 1}'])
def test_load_class_names_falls_back_on_bad_file(tmp_path, content):
    path = tmp_path / "names.json"
    path.write_text(content, encoding="utf-8")
    assert load_class_names(str(path)) == classifier_module._DEFAULT_CLASS_NAMES


def test_load_class_names_falls_back_when_missing(tmp_path):
    assert load_class_names(str(tmp_path / "nope.json")) == classifier_module._DEFAULT_CLASS_NAMES


# ---------- softmax warning ----------


class _FakeTensor:
    def __init__(self, arr):
        self._arr = arr

    def numpy(self):
        return self._arr


def _run_classifier_with_scores(scores):
    def infer(image_rgb_0_255):
        return {"output_0": _FakeTensor(np.array([scores], dtype=np.float32))}

    model = type("M", (), {"signatures": {"serving_default": infer}})()
    with patch.object(classifier_module, "get_model", return_value=model), patch.object(
        classifier_module, "letterbox_224", return_value=np.zeros((1, 224, 224, 3), dtype=np.float32)
    ):
        return TfGraphModelClassifier().predict_raw(b"x")


def test_softmax_fallback_logs_warning(caplog):
    with caplog.at_level(logging.WARNING, logger=classifier_module.logger.name):
        result = _run_classifier_with_scores([2.0, 1.0, 0.5, 0.1])
    assert any("softmax" in r.getMessage() for r in caplog.records)
    assert abs(sum(result.scores) - 1.0) < 1e-6


def test_valid_distribution_does_not_warn(caplog):
    with caplog.at_level(logging.WARNING, logger=classifier_module.logger.name):
        result = _run_classifier_with_scores([0.7, 0.1, 0.1, 0.1])
    assert not any("softmax" in r.getMessage() for r in caplog.records)
    assert result.predicted_category == "AC"


# ---------- shared image helper ----------


def test_detect_image_type():
    assert detect_image_type(JPEG) == "image/jpeg"
    assert detect_image_type(PNG) == "image/png"
    assert detect_image_type(WEBP) == "image/webp"
    assert detect_image_type(b"garbage") is None
    assert is_allowed_image(PNG) and not is_allowed_image(b"")


class _FakeDB:
    def add(self, obj):
        pass

    def commit(self):
        pass

    def refresh(self, obj):
        pass

    def close(self):
        pass


def test_create_report_rejects_content_type_mismatch():
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=uuid4(), role=UserRole.REPORTER)
    app.dependency_overrides[get_db] = lambda: _FakeDB()
    with patch("app.api.routes.reports.upload_report_photo") as upload:
        r = client.post(
            "/api/reports",
            files={"photo": ("a.jpg", PNG, "image/jpeg")},  # PNG bytes labeled as JPEG
            data={"location": "Gedung A", "description": "Rusak", "category": "AC"},
        )
    assert r.status_code == 415
    upload.assert_not_called()


# ---------- /health/ready ----------


class _OkDB:
    def execute(self, stmt):
        return None

    def close(self):
        pass


class _DownDB:
    def execute(self, stmt):
        raise RuntimeError("secret-host:5432 refused")

    def close(self):
        pass


def test_health_ready_ok_reports_model_state():
    app.dependency_overrides[get_db] = lambda: _OkDB()
    with patch.object(health_module, "is_model_loaded", return_value=True):
        r = client.get("/health/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": True, "model_loaded": True}


def test_health_ready_db_down_returns_503_without_leak():
    app.dependency_overrides[get_db] = lambda: _DownDB()
    with patch.object(health_module, "is_model_loaded", return_value=False):
        r = client.get("/health/ready")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable", "database": False, "model_loaded": False}
    assert "secret-host" not in r.text


def test_plain_health_unchanged():
    assert client.get("/health").json() == {"status": "ok"}
