# backend/tests/test_prediction_hardening.py
"""Tests for corrupt-image handling (422, no internal details) and the
thread-safe lazy model load. No TensorFlow model is loaded."""
import threading
import time
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.ai import loader
from app.ai.preprocessing import ImageDecodeError, decode_image_source_with_exif
from app.core.auth import CurrentUser, get_current_user
from app.main import app
from app.models import UserRole

client = TestClient(app)

# Valid JPEG signature, but the rest is garbage: passes the magic-byte check
# and fails inside Pillow.
CORRUPT_JPEG = b"\xff\xd8\xff" + b"not really a jpeg" * 10


@pytest.fixture
def as_reporter():
    user = CurrentUser(id=uuid4(), role=UserRole.REPORTER)
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.clear()


def test_decoder_raises_generic_error_without_internal_details():
    with pytest.raises(ImageDecodeError) as exc:
        decode_image_source_with_exif(CORRUPT_JPEG)
    assert str(exc.value) == "Gambar tidak dapat diproses."
    # still a ValueError, so older callers keep working
    assert isinstance(exc.value, ValueError)


@pytest.mark.parametrize("path", ["/api/predictions", "/api/ai/predict"])
def test_corrupt_image_returns_422_not_500(as_reporter, path):
    r = client.post(path, files={"photo": ("a.jpg", CORRUPT_JPEG, "image/jpeg")})
    assert r.status_code == 422
    body = r.text.lower()
    assert "pillow" not in body and "cannot identify" not in body


def test_model_load_happens_once_under_concurrency():
    calls = []

    class FakeLoaded:
        signatures = {"serving_default": lambda **kwargs: None}

    def slow_load(path):
        calls.append(path)
        time.sleep(0.2)  # widen the race window
        return FakeLoaded()

    results = []
    with patch.object(loader, "_model", None), patch.object(
        loader, "_loaded_model_path", None
    ), patch.object(loader.os.path, "exists", return_value=True), patch.object(
        loader.tf.saved_model, "load", side_effect=slow_load
    ):
        threads = [
            threading.Thread(
                target=lambda: results.append(loader.get_model("fake-path", warm_up=False))
            )
            for _ in range(5)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    assert len(calls) == 1
    assert len(results) == 5 and all(r is results[0] for r in results)
