# backend/tests/test_backend_safety_net.py
"""Safety-net tests: pin the current, intended behavior of the backend so that
later refactors (async/threadpool, auth hardening, pagination, ...) can be
verified. No network, no real database and no TensorFlow model are needed."""
import io
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from supabase_auth.errors import AuthApiError

from app.api.routes import reports as reports_module
from app.api.routes.reports import _is_allowed_image, _parse_category
from app.core.auth import CurrentUser, get_current_user
from app.core.config import Settings
from app.db.session import get_db
from app.main import app
from app.models import FacilityCategory, ReportStatus, UserRole
from app.schemas.report import ReportResponse, validate_report_text

client = TestClient(app)


def _make_image(fmt: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color="blue").save(buf, format=fmt)
    return buf.getvalue()


JPEG = _make_image("JPEG")
PNG = _make_image("PNG")
WEBP = _make_image("WEBP")


class FakeDB:
    """Minimal stand-in for a SQLAlchemy session."""

    def __init__(self, report=None):
        self.report = report
        self.added = []
        self.commits = 0
        self.get_kwargs = []

    def get(self, model, key, **kwargs):
        self.get_kwargs.append(kwargs)
        return self.report

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.commits += 1

    def refresh(self, obj):
        pass

    def close(self):
        pass


@pytest.fixture(autouse=True)
def _clean_overrides():
    yield
    app.dependency_overrides.clear()


def _as(role: UserRole, user_id=None) -> CurrentUser:
    user = CurrentUser(id=user_id or uuid4(), role=role)
    app.dependency_overrides[get_current_user] = lambda: user
    return user


def _use_db(db: FakeDB) -> FakeDB:
    app.dependency_overrides[get_db] = lambda: db
    return db


def _fake_response(report) -> ReportResponse:
    now = datetime.now(timezone.utc)
    return ReportResponse(
        id=uuid4(),
        reporter_id=uuid4(),
        photo_path="x/y.jpg",
        location="Gedung A",
        description="Rusak",
        category=FacilityCategory.AC,
        photo_url=None,
        admin_note=getattr(report, "admin_note", None),
        ai_category=None,
        final_category=FacilityCategory.AC,
        status=report.status,
        created_at=now,
        updated_at=now,
    )


# ---------- pure helpers ----------


def test_is_allowed_image_accepts_jpeg_png_webp():
    assert _is_allowed_image(JPEG)
    assert _is_allowed_image(PNG)
    assert _is_allowed_image(WEBP)


def test_is_allowed_image_rejects_garbage():
    assert not _is_allowed_image(b"bukan gambar")
    assert not _is_allowed_image(b"")
    assert not _is_allowed_image(b"RIFF\x00\x00\x00\x00WAVE")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("ac", FacilityCategory.AC),
        ("  Kursi ", FacilityCategory.KURSI),
        ("LAMPU", FacilityCategory.LAMPU),
        ("proyektor", FacilityCategory.PROYEKTOR),
        ("Lainnya", FacilityCategory.LAINNYA),
    ],
)
def test_parse_category_aliases(raw, expected):
    assert _parse_category(raw, "Kategori") is expected


def test_parse_category_invalid_raises_422():
    with pytest.raises(HTTPException) as exc:
        _parse_category("meja", "Kategori")
    assert exc.value.status_code == 422


def test_validate_report_text_strips_and_validates():
    assert validate_report_text("  Gedung A  ", "Lokasi", 255) == "Gedung A"
    with pytest.raises(ValueError):
        validate_report_text("   ", "Lokasi", 255)
    with pytest.raises(ValueError):
        validate_report_text("x" * 256, "Lokasi", 255)


def test_settings_helpers():
    s = Settings(_env_file=None, cors_origins=" http://a.com , http://b.com ,", max_upload_mb=2)
    assert s.cors_origin_list == ["http://a.com", "http://b.com"]
    assert s.max_upload_bytes == 2 * 1024 * 1024


# ---------- create_report validation ----------


def _post_report(photo=("a.jpg", JPEG, "image/jpeg"), **overrides):
    data = {"location": "Gedung A", "description": "AC bocor", "category": "AC"}
    data.update(overrides)
    return client.post("/api/reports", files={"photo": photo}, data=data)


def test_create_report_requires_auth():
    assert _post_report().status_code == 401


def test_create_report_rejects_wrong_content_type():
    _as(UserRole.REPORTER)
    _use_db(FakeDB())
    assert _post_report(photo=("a.gif", JPEG, "image/gif")).status_code == 415


def test_create_report_rejects_fake_image_content():
    _as(UserRole.REPORTER)
    _use_db(FakeDB())
    assert _post_report(photo=("a.jpg", b"bukan gambar", "image/jpeg")).status_code == 415


def test_create_report_rejects_oversized_photo():
    _as(UserRole.REPORTER)
    _use_db(FakeDB())
    big = JPEG + b"\x00" * (5 * 1024 * 1024 + 1)
    assert _post_report(photo=("a.jpg", big, "image/jpeg")).status_code == 413


@pytest.mark.parametrize(
    "overrides",
    [{"location": "   "}, {"description": ""}, {"category": "meja"}, {"ai_category": "meja"}],
)
def test_create_report_rejects_invalid_fields(overrides):
    _as(UserRole.REPORTER)
    db = _use_db(FakeDB())
    with patch.object(reports_module, "upload_report_photo") as upload:
        assert _post_report(**overrides).status_code == 422
    upload.assert_not_called()
    assert db.added == []


def test_create_report_success_stores_photo_and_pending_report():
    user = _as(UserRole.REPORTER)
    db = _use_db(FakeDB())
    with patch.object(reports_module, "upload_report_photo") as upload, patch.object(
        reports_module, "_serialize_report", side_effect=_fake_response
    ):
        response = _post_report(category="kursi", ai_category="Kursi")

    assert response.status_code == 201
    upload.assert_called_once()
    path, data, content_type = upload.call_args.args
    assert path.startswith(f"{user.id}/") and path.endswith(".jpg")
    assert data == JPEG and content_type == "image/jpeg"
    assert db.commits == 1 and len(db.added) == 1
    report = db.added[0]
    assert report.reporter_id == user.id
    assert report.status is ReportStatus.PENDING
    assert report.final_category is FacilityCategory.KURSI
    assert report.ai_category is FacilityCategory.KURSI


def test_create_report_storage_failure_means_no_db_row():
    _as(UserRole.REPORTER)
    db = _use_db(FakeDB())
    failure = HTTPException(status_code=502, detail="Foto laporan gagal disimpan.")
    with patch.object(reports_module, "upload_report_photo", side_effect=failure):
        assert _post_report().status_code == 502
    assert db.added == [] and db.commits == 0


# ---------- admin status transitions ----------

REPORT_ID = "00000000-0000-0000-0000-0000000000aa"


def _patch_status(db, new_status, note=None):
    body = {"status": new_status.value}
    if note is not None:
        body["admin_note"] = note
    with patch.object(reports_module, "_serialize_report", side_effect=_fake_response):
        return client.patch(f"/api/admin/reports/{REPORT_ID}/status", json=body)


@pytest.mark.parametrize(
    "current,new",
    [
        (ReportStatus.PENDING, ReportStatus.ACCEPTED),
        (ReportStatus.PENDING, ReportStatus.REJECTED),
        (ReportStatus.ACCEPTED, ReportStatus.COMPLETED),
    ],
)
def test_allowed_status_transitions(current, new):
    _as(UserRole.ADMIN)
    report = SimpleNamespace(status=current, admin_note=None)
    db = _use_db(FakeDB(report))
    response = _patch_status(db, new, note="catatan")
    assert response.status_code == 200
    assert report.status is new
    assert report.admin_note == "catatan"
    assert db.commits == 1


@pytest.mark.parametrize(
    "current,new",
    [
        (ReportStatus.PENDING, ReportStatus.COMPLETED),
        (ReportStatus.ACCEPTED, ReportStatus.REJECTED),
        (ReportStatus.ACCEPTED, ReportStatus.PENDING),
        (ReportStatus.REJECTED, ReportStatus.ACCEPTED),
        (ReportStatus.COMPLETED, ReportStatus.ACCEPTED),
    ],
)
def test_forbidden_status_transitions_return_409(current, new):
    _as(UserRole.ADMIN)
    report = SimpleNamespace(status=current, admin_note=None)
    db = _use_db(FakeDB(report))
    response = _patch_status(db, new)
    assert response.status_code == 409
    assert report.status is current
    assert db.commits == 0


def test_status_update_locks_the_report_row():
    _as(UserRole.ADMIN)
    report = SimpleNamespace(status=ReportStatus.PENDING, admin_note=None)
    db = _use_db(FakeDB(report))
    assert _patch_status(db, ReportStatus.ACCEPTED).status_code == 200
    assert db.get_kwargs == [{"with_for_update": True}]


def test_status_update_unknown_report_returns_404():
    _as(UserRole.ADMIN)
    db = _use_db(FakeDB(report=None))
    assert _patch_status(db, ReportStatus.ACCEPTED).status_code == 404


def test_status_update_forbidden_for_reporter():
    _as(UserRole.REPORTER)
    db = _use_db(FakeDB(SimpleNamespace(status=ReportStatus.PENDING, admin_note=None)))
    assert _patch_status(db, ReportStatus.ACCEPTED).status_code == 403
    assert db.commits == 0


# ---------- production auth behavior (must hold before AND after hardening) ----------


def _production_settings():
    return Settings(_env_file=None, app_env="production")


@pytest.mark.parametrize("token", ["dummy-token", "dev-token", "dev-mock-token-admin"])
def test_production_rejects_dev_tokens(token):
    _use_db(FakeDB())
    error = AuthApiError("invalid", 401, "bad_jwt")
    with patch("app.core.auth.get_settings", return_value=_production_settings()), patch(
        "app.core.auth.get_supabase_auth_client"
    ) as supabase:
        supabase.return_value.auth.get_user.side_effect = error
        response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_production_without_profile_returns_403():
    _use_db(FakeDB(report=None))  # FakeDB.get returns None -> no profile
    fake_user = SimpleNamespace(user=SimpleNamespace(id=str(uuid4())))
    with patch("app.core.auth.get_settings", return_value=_production_settings()), patch(
        "app.core.auth.get_supabase_auth_client"
    ) as supabase:
        supabase.return_value.auth.get_user.return_value = fake_user
        response = client.get("/api/auth/me", headers={"Authorization": "Bearer real-looking-token"})
    assert response.status_code == 403


def test_production_valid_token_returns_profile_role():
    user_id = uuid4()
    profile = SimpleNamespace(role=UserRole.ADMIN)
    _use_db(FakeDB(report=profile))  # FakeDB.get returns the profile
    fake_user = SimpleNamespace(user=SimpleNamespace(id=str(user_id)))
    with patch("app.core.auth.get_settings", return_value=_production_settings()), patch(
        "app.core.auth.get_supabase_auth_client"
    ) as supabase:
        supabase.return_value.auth.get_user.return_value = fake_user
        response = client.get("/api/auth/me", headers={"Authorization": "Bearer real-token"})
    assert response.status_code == 200
    assert response.json() == {"id": str(user_id), "role": "admin"}
