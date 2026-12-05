# backend/tests/test_admin_note_rules.py
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, get_current_user
from app.db.session import get_db
from app.main import app
from app.models import FacilityCategory, ReportStatus, UserRole

client = TestClient(app)
REPORT_ID = uuid4()


class _DB:
    def __init__(self, report):
        self.report = report
        self.commits = 0

    def get(self, model, key, **kwargs):
        return self.report

    def commit(self):
        self.commits += 1

    def refresh(self, obj):
        pass

    def close(self):
        pass


def _report(status, note=None):
    return SimpleNamespace(
        id=REPORT_ID,
        reporter_id=uuid4(),
        photo_path="u/p.jpg",
        location="Gedung A",
        description="Rusak",
        category=FacilityCategory.AC,
        photo_url="",
        admin_note=note,
        ai_category=None,
        final_category=FacilityCategory.AC,
        status=status,
        status_changed_by=None,
        status_changed_at=None,
        created_at="2026-12-01T00:00:00Z",
        updated_at="2026-12-01T00:00:00Z",
    )


@pytest.fixture(autouse=True)
def _admin():
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=uuid4(), role=UserRole.ADMIN)
    yield
    app.dependency_overrides.clear()


def _patch(report, body):
    db = _DB(report)
    app.dependency_overrides[get_db] = lambda: db
    return client.patch(f"/api/admin/reports/{REPORT_ID}/status", json=body), db


@pytest.mark.parametrize("note", [None, "", "   "])
def test_rejection_requires_note(note):
    report = _report(ReportStatus.PENDING)
    body = {"status": "rejected"}
    if note is not None:
        body["admin_note"] = note
    resp, db = _patch(report, body)
    assert resp.status_code == 422
    assert report.status is ReportStatus.PENDING
    assert db.commits == 0


def test_overlong_note_rejected():
    resp, _ = _patch(_report(ReportStatus.PENDING), {"status": "rejected", "admin_note": "x" * 1001})
    assert resp.status_code == 422


def test_note_with_html_tag_rejected():
    resp, _ = _patch(
        _report(ReportStatus.PENDING),
        {"status": "rejected", "admin_note": "<img src=x onerror=alert(1)>"},
    )
    assert resp.status_code == 422


def test_blank_note_on_accept_keeps_existing_note():
    report = _report(ReportStatus.PENDING, note="Catatan awal")
    resp, _ = _patch(report, {"status": "accepted", "admin_note": "   "})
    assert resp.status_code == 200
    assert report.admin_note == "Catatan awal"
