# backend/tests/test_tech_debt.py
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.routes import auth as auth_route
from app.core import auth as core_auth
from app.core.auth import CurrentUser, get_current_user
from app.core.config import Settings
from app.db.session import get_db
from app.main import app
from app.models import FacilityCategory, ReportStatus, UserRole

client = TestClient(app)


class _ReportDB:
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


class _ProfileDB:
    def __init__(self, profile):
        self.profile = profile

    def get(self, model, key, **kwargs):
        return self.profile

    def close(self):
        pass


def test_update_report_status_preserves_admin_note_and_records_auditor():
    admin_id = uuid4()
    report_id = uuid4()
    report = SimpleNamespace(
        id=report_id,
        reporter_id=uuid4(),
        photo_path="u/p.jpg",
        location="Gedung A",
        description="Rusak",
        category=FacilityCategory.AC,
        photo_url="",
        admin_note="Catatan awal",
        ai_category=FacilityCategory.AC,
        final_category=FacilityCategory.AC,
        status=ReportStatus.ACCEPTED,
        status_changed_by=None,
        status_changed_at=None,
        created_at="2026-12-01T00:00:00Z",
        updated_at="2026-12-01T00:00:00Z",
    )
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=admin_id, role=UserRole.ADMIN)
    app.dependency_overrides[get_db] = lambda: _ReportDB(report)
    try:
        resp = client.patch(
            f"/api/admin/reports/{report_id}/status",
            json={"status": "completed"},
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["admin_note"] == "Catatan awal"
    assert body["status_changed_by"] == str(admin_id)
    assert body["status_changed_at"] is not None


def test_inactive_profile_rejected_in_get_current_user():
    user_id = uuid4()
    profile = SimpleNamespace(role=UserRole.REPORTER, is_active=False)
    app.dependency_overrides[get_db] = lambda: _ProfileDB(profile)
    try:
        with patch.object(
            core_auth, "get_settings", return_value=Settings(_env_file=None, app_env="production")
        ), patch.object(core_auth, "get_supabase_auth_client") as sb:
            sb.return_value.auth.get_user.return_value = SimpleNamespace(
                user=SimpleNamespace(id=str(user_id))
            )
            r = client.get("/api/auth/me", headers={"Authorization": "Bearer valid-jwt"})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 403


def test_inactive_profile_rejected_in_login():
    user_id = uuid4()
    profile = SimpleNamespace(role=UserRole.REPORTER, is_active=False)
    app.dependency_overrides[get_db] = lambda: _ProfileDB(profile)
    try:
        with patch.object(
            auth_route, "get_settings", return_value=Settings(_env_file=None, app_env="production")
        ), patch.object(auth_route, "get_supabase_auth_client") as sb:
            sb.return_value.auth.sign_in_with_password.return_value = SimpleNamespace(
                user=SimpleNamespace(id=str(user_id)),
                session=SimpleNamespace(access_token="sb-jwt"),
            )
            r = client.post(
                "/api/auth/login",
                json={"email": "user@kampus.ac.id", "password": "password123"},
            )
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 403


def test_migration_004_loads_cleanly():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "004_tech_debt_hardening.py"
    spec = importlib.util.spec_from_file_location("m004", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.revision == "004_tech_debt_hardening"
    assert mod.down_revision == "003_add_admin_note"
    assert callable(mod.upgrade) and callable(mod.downgrade)
