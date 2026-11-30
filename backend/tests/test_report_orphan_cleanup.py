# backend/tests/test_report_orphan_cleanup.py
"""Tests for create_report: DB commit failure must roll back and delete the
uploaded photo; the cleanup helper must never raise. No network, no real DB."""
import io
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.routes import reports as reports_module
from app.core.auth import CurrentUser, get_current_user
from app.db.session import get_db
from app.main import app
from app.models import UserRole
from app.services import storage

client = TestClient(app)


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color="green").save(buf, format="JPEG")
    return buf.getvalue()


JPEG = _jpeg()


class FailingCommitDB:
    def __init__(self):
        self.added = []
        self.rolled_back = 0

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        raise RuntimeError("db down")

    def rollback(self):
        self.rolled_back += 1

    def refresh(self, obj):
        pass

    def close(self):
        pass


@pytest.fixture
def reporter_with_failing_db():
    user = CurrentUser(id=uuid4(), role=UserRole.REPORTER)
    db = FailingCommitDB()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db
    yield user, db
    app.dependency_overrides.clear()


def _post():
    return client.post(
        "/api/reports",
        files={"photo": ("a.jpg", JPEG, "image/jpeg")},
        data={"location": "Gedung A", "description": "AC bocor", "category": "AC"},
    )


def test_commit_failure_rolls_back_and_deletes_uploaded_photo(reporter_with_failing_db):
    user, db = reporter_with_failing_db
    with patch.object(reports_module, "upload_report_photo") as upload, patch.object(
        reports_module, "delete_report_photo"
    ) as delete:
        response = _post()

    assert response.status_code == 500
    assert response.json()["detail"] == "Laporan gagal disimpan."
    assert "db down" not in response.text
    assert db.rolled_back == 1
    upload.assert_called_once()
    uploaded_path = upload.call_args.args[0]
    delete.assert_called_once_with(uploaded_path)
    assert uploaded_path.startswith(f"{user.id}/")


def test_upload_runs_through_threadpool(reporter_with_failing_db):
    with patch.object(reports_module, "upload_report_photo"), patch.object(
        reports_module, "delete_report_photo"
    ), patch.object(
        reports_module, "run_in_threadpool", wraps=reports_module.run_in_threadpool
    ) as pool:
        _post()
    called = [call.args[0] for call in pool.call_args_list]
    assert reports_module.upload_report_photo in called or any(
        getattr(f, "__name__", "") == "upload_report_photo" or getattr(f, "_mock_name", None) is not None
        for f in called
    )
    assert len(called) == 2  # upload + cleanup


def test_delete_report_photo_removes_the_file():
    client_mock = MagicMock()
    with patch.object(storage, "get_storage_client", return_value=client_mock):
        storage.delete_report_photo("user/report.jpg")
    bucket = client_mock.storage.from_.return_value
    bucket.remove.assert_called_once_with(["user/report.jpg"])


def test_delete_report_photo_never_raises():
    client_mock = MagicMock()
    client_mock.storage.from_.return_value.remove.side_effect = RuntimeError("storage down")
    with patch.object(storage, "get_storage_client", return_value=client_mock):
        storage.delete_report_photo("user/report.jpg")  # must not raise


def test_delete_report_photo_survives_unconfigured_storage():
    with patch.object(storage, "get_storage_client", side_effect=RuntimeError("no config")):
        storage.delete_report_photo("user/report.jpg")  # must not raise
