# backend/tests/test_sso_fixes.py
"""Regression tests for back-channel logout retry, sid matching, and review dedup."""
import time
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.session import create_user_session, revoke_sso_sessions_by_subject
from app.models import AccountLinkReview, Profile, UserRole, UserSession
from app.models.sso import SsoReplayJti
from app.services import sso as sso_service
from app.services.sso import SsoError, provision_or_get_sso_profile

from tests.test_sso import _sso_settings, db_session  # noqa: F401  (fixture re-export)


def _make_profile(db, sub):
    profile = Profile(
        id=uuid4(),
        full_name="SSO User",
        role=UserRole.REPORTER,
        is_active=True,
        mysuka_user_id=sub,
        auth_source="mysuka",
        status="active",
    )
    db.add(profile)
    db.commit()
    return profile


def test_logout_with_sid_revokes_session_stored_without_sid(db_session):
    settings = _sso_settings()
    sub = uuid4()
    profile = _make_profile(db_session, sub)
    _, sess = create_user_session(
        db_session,
        profile_id=profile.id,
        auth_source="mysuka",
        settings=settings,
        mysuka_sub=sub,
        mysuka_sid=None,
    )
    assert revoke_sso_sessions_by_subject(db_session, sub, "central-sid-1") == 1
    db_session.refresh(sess)
    assert sess.revoked_at is not None


def test_logout_with_sid_does_not_revoke_other_sid(db_session):
    settings = _sso_settings()
    sub = uuid4()
    profile = _make_profile(db_session, sub)
    _, sess = create_user_session(
        db_session,
        profile_id=profile.id,
        auth_source="mysuka",
        settings=settings,
        mysuka_sub=sub,
        mysuka_sid="other-device",
    )
    assert revoke_sso_sessions_by_subject(db_session, sub, "central-sid-1") == 0
    db_session.refresh(sess)
    assert sess.revoked_at is None


def test_replayed_logout_jti_still_revokes_sessions(db_session):
    from fastapi.testclient import TestClient

    from app.api.routes import sso as sso_route
    from app.db.session import get_db
    from app.main import app
    from tests.test_sso import _sign_jwt, _test_jwks
    from types import SimpleNamespace

    settings = _sso_settings()
    sub = uuid4()
    profile = _make_profile(db_session, sub)
    _, sess = create_user_session(
        db_session,
        profile_id=profile.id,
        auth_source="mysuka",
        settings=settings,
        mysuka_sub=sub,
    )
    logout_jti = str(uuid4())
    logout_jwt = _sign_jwt(
        {
            "iss": "https://mysuka.web.id",
            "aud": "campusfix",
            "sub": str(sub),
            "iat": int(time.time()),
            "exp": int(time.time()) + 60,
            "jti": logout_jti,
            "typ": "mysuka_backchannel_logout",
        }
    )
    jwks_resp = SimpleNamespace(status_code=200, json=_test_jwks, raise_for_status=lambda: None)
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    try:
        original_revoke = sso_route.revoke_sso_sessions_by_subject

        with patch.object(sso_route, "get_settings", return_value=settings), patch(
            "app.services.sso.httpx.Client"
        ) as mock_http:
            mock_http.return_value.__enter__.return_value.get.return_value = jwks_resp

            def revoke_then_fail(db, subject, session_id, *, commit):
                original_revoke(db, subject, session_id, commit=commit)
                raise RuntimeError("db blip")

            with patch.object(sso_route, "revoke_sso_sessions_by_subject", side_effect=revoke_then_fail):
                try:
                    client.post("/campusfix/sso/backchannel-logout", json={"logout_token": logout_jwt})
                except RuntimeError:
                    pass
            db_session.refresh(sess)
            assert sess.revoked_at is None
            jti = db_session.get(SsoReplayJti, logout_jti)
            assert jti is None

            # Retry with the same token: must revoke now.
            retry = client.post("/campusfix/sso/backchannel-logout", json={"logout_token": logout_jwt})
            assert retry.status_code == 200
            assert retry.json()["revoked"] == 1
            assert retry.json()["idempotent"] is False
            db_session.refresh(sess)
            assert sess.revoked_at is not None

            _, newer_session = create_user_session(
                db_session,
                profile_id=profile.id,
                auth_source="mysuka",
                settings=settings,
                mysuka_sub=sub,
            )
            replay = client.post("/campusfix/sso/backchannel-logout", json={"logout_token": logout_jwt})
            assert replay.status_code == 200
            assert replay.json() == {"status": "ok", "revoked": 0, "idempotent": True}
            db_session.refresh(newer_session)
            assert newer_session.revoked_at is None
    finally:
        app.dependency_overrides.clear()


def test_repeated_login_conflict_reuses_single_pending_review(db_session):
    settings = _sso_settings()
    db_session.add(
        Profile(
            id=uuid4(),
            full_name="Local",
            role=UserRole.REPORTER,
            email="dup@uin-suka.ac.id",
            auth_source="local",
        )
    )
    db_session.commit()
    sub = uuid4()
    claims = {"name": "Dup", "email": "dup@uin-suka.ac.id", "status": "active"}
    original_commit = db_session.commit
    triggered_conflict = False

    def commit_with_competing_review():
        nonlocal triggered_conflict
        if not triggered_conflict:
            pending = next(item for item in db_session.new if isinstance(item, AccountLinkReview))
            db_session.expunge(pending)
            competing = AccountLinkReview(
                mysuka_sub=sub,
                candidate_email=claims["email"],
                reason="existing_local_email_match",
                status="pending",
            )
            db_session.add(competing)
            original_commit()
            db_session.add(pending)
            triggered_conflict = True
        original_commit()

    with patch.object(db_session, "commit", side_effect=commit_with_competing_review):
        for _ in range(3):
            try:
                provision_or_get_sso_profile(db_session, sub, claims, settings)
            except SsoError as exc:
                assert exc.status_code == 409
    assert triggered_conflict

    reviews = list(db_session.scalars(select(AccountLinkReview)))
    assert len(reviews) == 1


def test_model_indexes_match_link_reconciliation_migration():
    from app.models import Profile

    assert "ix_profiles_email" in {index.name for index in Profile.__table__.indexes}
    pending_index = next(
        index
        for index in AccountLinkReview.__table__.indexes
        if index.name == "ux_account_link_reviews_pending_sub"
    )
    assert pending_index.unique
    assert str(pending_index.dialect_options["postgresql"]["where"]) == "status = 'pending'"
