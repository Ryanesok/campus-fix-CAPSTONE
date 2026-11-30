# backend/tests/test_api.py
import io
from PIL import Image
import pytest
from uuid import uuid4
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, get_current_user
from app.main import app
from app.models import UserRole

client = TestClient(app)


@pytest.fixture
def as_reporter():
    user = CurrentUser(id=uuid4(), role=UserRole.REPORTER)
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.clear()

# Generate valid tiny JPEG bytes for testing
img = Image.new("RGB", (32, 32), color="red")
buf = io.BytesIO()
img.save(buf, format="JPEG")
JPEG = buf.getvalue()


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_predict_ok(as_reporter):
    r = client.post("/api/predictions", files={"photo": ("a.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 200
    assert r.json()["prediction"]["category"] in {"AC", "KURSI", "LAMPU", "PROYEKTOR"}


def test_predict_ai_endpoint_ok(as_reporter):
    r = client.post("/api/ai/predict", files={"photo": ("a.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 200
    assert r.json()["prediction"]["category"] in {"AC", "KURSI", "LAMPU", "PROYEKTOR"}


def test_predict_rejects_non_image(as_reporter):
    r = client.post("/api/predictions", files={"photo": ("a.jpg", b"bukan gambar", "image/jpeg")})
    assert r.status_code == 415


def test_predict_requires_file(as_reporter):
    assert client.post("/api/predictions").status_code == 422


def test_predict_requires_authentication():
    r = client.post("/api/predictions", files={"photo": ("a.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 401


def test_predict_ai_endpoint_requires_authentication():
    r = client.post("/api/ai/predict", files={"photo": ("a.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 401

