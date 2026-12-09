# backend/tests/test_image_size_limit.py
"""Tests for the pixel-count limit that guards against decompression bombs.
No TensorFlow model is loaded."""
import io
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.ai import preprocessing
from app.ai.preprocessing import (
    MAX_INPUT_PIXELS,
    ImageDecodeError,
    decode_image_source_with_exif,
)
from app.core.auth import CurrentUser, get_current_user
from app.main import app
from app.models import UserRole

client = TestClient(app)


def _png(width: int, height: int) -> bytes:
    buf = io.BytesIO()
    Image.new("L", (width, height), color=0).save(buf, format="PNG", compress_level=9)
    return buf.getvalue()


# Small on disk (a few KB) but declares more pixels than the limit allows.
HUGE_PNG = _png(6000, 5000)  # 30 MP > 25 MP


@pytest.fixture
def as_reporter():
    user = CurrentUser(id=uuid4(), role=UserRole.REPORTER)
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.clear()


def test_huge_png_is_small_on_disk():
    # sanity check: it passes the 5 MB upload limit, so only the pixel check stops it
    assert len(HUGE_PNG) < 5 * 1024 * 1024


def test_decoder_rejects_oversized_dimensions_before_full_decode():
    with patch.object(Image.Image, "load") as load:
        with pytest.raises(ImageDecodeError) as exc:
            decode_image_source_with_exif(HUGE_PNG)
    load.assert_not_called()
    assert str(exc.value) == "Gambar tidak dapat diproses."


def test_decoder_accepts_image_at_the_limit():
    with patch.object(preprocessing, "MAX_INPUT_PIXELS", 100 * 100):
        img = decode_image_source_with_exif(_png(100, 100))
    assert img.size == (100, 100)


def test_decoder_rejects_image_just_over_the_limit():
    with patch.object(preprocessing, "MAX_INPUT_PIXELS", 100 * 100):
        with pytest.raises(ImageDecodeError):
            decode_image_source_with_exif(_png(101, 100))


def test_normal_image_still_decodes():
    img = decode_image_source_with_exif(_png(640, 480))
    assert img.size == (640, 480) and img.mode == "RGB"


def test_limit_is_above_typical_phone_photos():
    assert MAX_INPUT_PIXELS >= 12_000_000


@pytest.mark.parametrize("path", ["/api/predictions", "/api/ai/predict"])
def test_oversized_image_returns_422(as_reporter, path):
    r = client.post(path, files={"photo": ("big.png", HUGE_PNG, "image/png")})
    assert r.status_code == 422
