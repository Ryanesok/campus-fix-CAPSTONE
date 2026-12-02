# backend/tests/test_signed_url_batching.py
"""List endpoints must fetch signed photo URLs with ONE batch call, fall back to
the single-URL function for missing paths, and the batch helper must never raise.
No network, no real database."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.routes import reports as reports_module
from app.core.auth import CurrentUser, get_current_user
from app.core.config import Settings
from app.db.session import get_db
from app.main import app
from app.models import FacilityCategory, ReportStatus, UserRole
from app.services import storage

client = TestClient(app)


def _report(path):
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        id=uuid4(),
        reporter_id=uuid4(),
        photo_path=path,
        location="Gedung A",
        description="Rusak",
        category=FacilityCategory.AC,
        photo_url=None,
        admin_note=None,
        ai_category=None,
        final_category=FacilityCategory.AC,
        status=ReportStatus.PENDING,
        created_at=now,
        updated_at=now,
    )


class FakeDB:
    def __init__(self, reports):
        self.reports = reports

    def scalars(self, stmt):
        return iter(self.reports)

    def close(self):
        pass


@pytest.fixture(autouse=True)
def _clean():
    yield
    app.dependency_overrides.clear()


def _login_admin_with(reports):
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=uuid4(), role=UserRole.ADMIN)
    app.dependency_overrides[get_db] = lambda: FakeDB(reports)


def test_admin_list_uses_one_batch_call_for_all_photos():
    reports = [_report(f"u/{i}.jpg") for i in range(5)]
    _login_admin_with(reports)
    batch = {r.photo_path: f"https://signed/{r.photo_path}" for r in reports}
    with patch.object(reports_module, "get_report_photo_urls", return_value=batch) as many, patch.object(
        reports_module, "get_report_photo_url"
    ) as single:
        response = client.get("/api/admin/reports")
    assert response.status_code == 200
    many.assert_called_once()
    single.assert_not_called()
    urls = {item["photo_path"]: item["photo_url"] for item in response.json()}
    assert urls == batch


def test_missing_path_in_batch_falls_back_to_single_url():
    reports = [_report("u/ok.jpg"), _report("u/missing.jpg")]
    _login_admin_with(reports)
    with patch.object(
        reports_module, "get_report_photo_urls", return_value={"u/ok.jpg": "https://signed/ok"}
    ), patch.object(
        reports_module, "get_report_photo_url", return_value="https://fallback/missing"
    ) as single:
        response = client.get("/api/admin/reports")
    assert response.status_code == 200
    single.assert_called_once_with("u/missing.jpg")
    urls = {item["photo_path"]: item["photo_url"] for item in response.json()}
    assert urls == {"u/ok.jpg": "https://signed/ok", "u/missing.jpg": "https://fallback/missing"}


def _configured():
    return Settings(_env_file=None, supabase_url="https://x.supabase.co", supabase_storage_bucket="b")


def test_batch_helper_returns_only_successful_paths_and_dedupes():
    client_mock = MagicMock()
    bucket = client_mock.storage.from_.return_value
    bucket.create_signed_urls.return_value = [
        {"path": "a.jpg", "signedURL": "https://s/a", "error": None},
        {"path": "b.jpg", "signedURL": "", "error": "not found"},
    ]
    with patch.object(storage, "get_settings", return_value=_configured()), patch.object(
        storage, "get_storage_client", return_value=client_mock
    ):
        result = storage.get_report_photo_urls(["a.jpg", "b.jpg", "a.jpg"])
    assert result == {"a.jpg": "https://s/a"}
    bucket.create_signed_urls.assert_called_once_with(["a.jpg", "b.jpg"], 3600)


def test_batch_helper_never_raises():
    client_mock = MagicMock()
    client_mock.storage.from_.return_value.create_signed_urls.side_effect = RuntimeError("down")
    with patch.object(storage, "get_settings", return_value=_configured()), patch.object(
        storage, "get_storage_client", return_value=client_mock
    ):
        assert storage.get_report_photo_urls(["a.jpg"]) == {}


def test_batch_helper_skips_call_when_no_paths_or_unconfigured():
    client_mock = MagicMock()
    with patch.object(storage, "get_settings", return_value=_configured()), patch.object(
        storage, "get_storage_client", return_value=client_mock
    ):
        assert storage.get_report_photo_urls([]) == {}
    with patch.object(storage, "get_settings", return_value=Settings(_env_file=None)), patch.object(
        storage, "get_storage_client", return_value=client_mock
    ):
        assert storage.get_report_photo_urls(["a.jpg"]) == {}
    client_mock.storage.from_.assert_not_called()
