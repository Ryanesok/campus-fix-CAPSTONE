# backend/tests/test_activity_paths.py
from uuid import uuid4
from unittest.mock import patch
from inspect import iscoroutinefunction

import pytest

from app.core.auth import CurrentUser, _is_non_activity_path
from app.core.session import create_user_session
from app.models import FacilityCategory, Profile, Report, ReportStatus, UserRole
from app.schemas.report import ReportStatusUpdate
from app.api.routes import reports as reports_route

from tests.test_sso import _sso_settings, db_session  # noqa: F401


@pytest.mark.parametrize(
    "path",
    [
        "/api/auth/me",
        "/api/auth/me/",
        "/campusfix/api/auth/me",
        "/api/auth/session",
    ],
)
def test_polling_paths_are_not_activity(path):
    assert _is_non_activity_path(path) is True


@pytest.mark.parametrize(
    "path",
    [
        "/api/reports",
        "/api/reports/me",
        "/api/admin/reports",
        "/api/auth/logout",
        "/api/auth/menu",
    ],
)
def test_real_actions_count_as_activity(path):
    assert _is_non_activity_path(path) is False


def test_update_report_status_reports_sso_activity_directly(db_session):  # noqa: F811
    assert not iscoroutinefunction(reports_route.update_report_status)
    settings = _sso_settings()
    profile = Profile(id=uuid4(), role=UserRole.ADMIN, auth_source="mysuka")
    db_session.add(profile)
    db_session.commit()
    _, session_row = create_user_session(
        db_session,
        profile_id=profile.id,
        auth_source="mysuka",
        settings=settings,
        mysuka_sub=uuid4(),
    )
    report = Report(
        reporter_id=profile.id,
        photo_path="test/report.jpg",
        location="Gedung A",
        description="Kursi rusak",
        final_category=FacilityCategory.KURSI,
        status=ReportStatus.PENDING,
    )
    db_session.add(report)
    db_session.commit()

    threadpool_calls = []

    current_admin = CurrentUser(
        id=profile.id,
        role=UserRole.ADMIN,
        auth_source="mysuka",
        session_id=session_row.id,
    )
    with patch.object(reports_route, "run_in_threadpool", side_effect=AssertionError), patch.object(
        reports_route, "report_meaningful_activity", side_effect=lambda *args: threadpool_calls.append(args)
    ), patch.object(
        reports_route, "get_settings", return_value=settings
    ), patch.object(
        reports_route, "get_report_photo_url", return_value="https://storage.example/report.jpg"
    ):
        response = reports_route.update_report_status(
            report.id,
            ReportStatusUpdate(status=ReportStatus.ACCEPTED),
            current_admin,
            db_session,
        )

    assert len(threadpool_calls) == 1
    assert threadpool_calls[0][:2] == (session_row, "update_report_status")
    assert threadpool_calls[0][2] is settings
    assert response.status is ReportStatus.ACCEPTED
