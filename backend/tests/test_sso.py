# backend/tests/test_sso.py
import base64
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import Column, Table, create_engine, select, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import auth as auth_route
from app.api.routes import sso as sso_route
from app.core import auth as core_auth
from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.core.session import create_user_session
from app.db.base import Base
from app.db.session import get_db
from app.main import app, validate_startup_security
from app.models import AccountLinkReview, Profile, UserRole, UserSession
from app.models.sso import SsoTransaction
from app.services import sso as sso_service
from app.services.sso import (
    SsoError,
    generate_pkce_pair,
    jwks_client,
    provision_or_get_sso_profile,
    validate_internal_return_to,
    verify_handoff_jwt,
)

# Generate a test RSA keypair once for the test module
_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLIC_KEY = _PRIVATE_KEY.public_key()
_TEST_KID = "test-kid-2026"


def _int_to_b64url(val: int) -> str:
    raw = val.to_bytes((val.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _test_jwks() -> dict:
    numbers = _PUBLIC_KEY.public_numbers()
    return {
        "keys": [
            {
                "kty": "RSA",
                "use": "sig",
                "alg": "RS256",
                "kid": _TEST_KID,
                "n": _int_to_b64url(numbers.n),
                "e": _int_to_b64url(numbers.e),
            }
        ]
    }


def _sso_settings(**overrides) -> Settings:
    defaults = dict(
        _env_file=None,
        app_env="production",
        allow_dev_auth=False,
        sso_enabled=True,
        mysuka_issuer="https://mysuka.web.id",
        mysuka_client_id="campusfix",
        mysuka_client_secret="test-secret",
        mysuka_callback_url="https://mysuka.web.id/campusfix/sso-callback",
        mysuka_jwks_url="https://mysuka.web.id/.well-known/jwks.json",
        mysuka_launch_url="https://mysuka.web.id/api/sso/launch",
        mysuka_exchange_url="https://mysuka.web.id/api/sso/exchange",
        mysuka_dashboard_path="/campusfix/dashboard",
        session_secret="test-session-secret",
        session_cookie_secure=False,
        supabase_url="https://example.supabase.co",
        supabase_service_role_key="service-role-test",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _sign_jwt(claims: dict, *, kid: str = _TEST_KID, key=_PRIVATE_KEY, alg: str = "RS256") -> str:
    return jwt.encode(claims, key, algorithm=alg, headers={"kid": kid})


def _valid_handoff_claims(sub: str | None = None, **overrides) -> dict:
    now = int(time.time())
    data = {
        "iss": "https://mysuka.web.id",
        "aud": "campusfix",
        "sub": sub or str(uuid4()),
        "iat": now,
        "exp": now + 60,
        "jti": str(uuid4()),
        "typ": "mysuka_sso",
        "service_id": "campusfix",
        "sid": "central-sid-1",
        "profile": {
            "nim_nip": "22106050001",
            "email": "mhs@student.uin-suka.ac.id",
            "name": "Budi Santoso",
            "role": "MAHASISWA",
            "status": "active",
            "photo_url": "https://mysuka.web.id/photo.webp",
        },
    }
    data.update(overrides)
    return data


@pytest.fixture()
def db_session():
    if "auth.users" not in Base.metadata.tables:
        Table(
            "users",
            Base.metadata,
            Column("id", PgUUID(as_uuid=True), primary_key=True),
            schema="auth",
        )
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.connect() as conn:
        conn.execute(text("ATTACH DATABASE ':memory:' AS auth"))
        conn.commit()
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture(autouse=True)
def _reset_caches():
    jwks_client.clear()
    rate_limiter.reset()
    yield
    jwks_client.clear()
    rate_limiter.reset()
    app.dependency_overrides.clear()


def test_pkce_and_return_to_validation():
    verifier, challenge = generate_pkce_pair()
    assert len(verifier) >= 43
    assert "=" not in challenge
    assert validate_internal_return_to("/campusfix/riwayat", "/campusfix/dashboard") == "/campusfix/riwayat"
    assert validate_internal_return_to("https://evil.com", "/campusfix/dashboard") == "/campusfix/dashboard"
    assert validate_internal_return_to("//evil.com", "/campusfix/dashboard") == "/campusfix/dashboard"


def test_startup_guard_requires_sso_secrets_when_enabled():
    incomplete = _sso_settings(mysuka_client_secret="")
    with patch("app.main.get_settings", return_value=incomplete):
        with pytest.raises(RuntimeError):
            validate_startup_security()


def test_handoff_jwt_validation_rejects_invalid_tokens(db_session):
    settings = _sso_settings()
    jwks_resp = SimpleNamespace(status_code=200, json=_test_jwks, raise_for_status=lambda: None)

    with patch("app.services.sso.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.get.return_value = jwks_resp

        # Valid token succeeds once, replay fails on second use
        claims = _valid_handoff_claims()
        token = _sign_jwt(claims)
        decoded = verify_handoff_jwt(token, settings, db_session)
        assert decoded["sub"] == claims["sub"]

        with pytest.raises(SsoError):
            verify_handoff_jwt(token, settings, db_session)

        # alg=HS256 rejected
        hs_token = jwt.encode(_valid_handoff_claims(), "secret", algorithm="HS256", headers={"kid": _TEST_KID})
        with pytest.raises(SsoError):
            verify_handoff_jwt(hs_token, settings, db_session)

        # Wrong issuer, audience, service_id, typ, unknown kid, inactive status
        for bad_claims in [
            _valid_handoff_claims(iss="https://evil.example"),
            _valid_handoff_claims(aud="siska"),
            _valid_handoff_claims(service_id="siska"),
            _valid_handoff_claims(typ="other"),
            _valid_handoff_claims(exp=int(time.time()) - 120),
            _valid_handoff_claims(iat=int(time.time()) + 120),
            _valid_handoff_claims(profile={"status": "inactive"}),
        ]:
            with pytest.raises(SsoError):
                verify_handoff_jwt(_sign_jwt(bad_claims), settings, db_session)

        with pytest.raises(SsoError):
            verify_handoff_jwt(_sign_jwt(_valid_handoff_claims(), kid="unknown-kid"), settings, db_session)


def test_jit_provisioning_maps_sub_and_preserves_local_role(db_session):
    settings = _sso_settings()
    sub = uuid4()
    auth_uid = uuid4()
    fake_admin_sb = SimpleNamespace(
        auth=SimpleNamespace(
            admin=SimpleNamespace(
                create_user=lambda payload: SimpleNamespace(user=SimpleNamespace(id=str(auth_uid))),
                delete_user=lambda uid: None,
            )
        )
    )

    with patch.object(sso_service, "get_supabase_admin_client", return_value=fake_admin_sb):
        # Global STAF must still map to local REPORTER
        profile = provision_or_get_sso_profile(
            db_session,
            sub,
            {"name": "Staf Kampus", "email": "staf@uin-suka.ac.id", "role": "STAF", "status": "active"},
            settings,
        )
        assert profile.id == auth_uid
        assert profile.mysuka_user_id == sub
        assert profile.role == UserRole.REPORTER

        # Promote locally to ADMIN; subsequent SSO login must NOT overwrite local role
        profile.role = UserRole.ADMIN
        db_session.commit()

        profile2 = provision_or_get_sso_profile(
            db_session,
            sub,
            {"name": "Staf Updated", "email": "staf@uin-suka.ac.id", "role": "MAHASISWA", "status": "active"},
            settings,
        )
        assert profile2.id == auth_uid
        assert profile2.role == UserRole.ADMIN
        assert profile2.full_name == "Staf Updated"
        assert len(list(db_session.scalars(select(Profile).where(Profile.mysuka_user_id == sub)))) == 1


def test_jit_concurrent_first_login_integrity_error_cleans_up_orphan(db_session):
    settings = _sso_settings()
    sub = uuid4()
    candidate_auth_id = uuid4()
    winner_auth_id = uuid4()
    auth_users = set()
    deleted_users = []

    def create_user(_payload):
        auth_users.add(candidate_auth_id)
        return SimpleNamespace(user=SimpleNamespace(id=str(candidate_auth_id)))

    def delete_user(user_id):
        user_uuid = UUID(str(user_id))
        deleted_users.append(user_uuid)
        auth_users.discard(user_uuid)

    fake_admin_sb = SimpleNamespace(
        auth=SimpleNamespace(
            admin=SimpleNamespace(create_user=create_user, delete_user=delete_user)
        )
    )
    original_commit = db_session.commit
    injected_conflict = False

    def commit_with_competing_login():
        nonlocal injected_conflict
        if not injected_conflict:
            candidate = next(
                item
                for item in db_session.new
                if isinstance(item, Profile) and item.mysuka_user_id == sub
            )
            db_session.expunge(candidate)
            winner = Profile(
                id=winner_auth_id,
                full_name="Concurrent Login",
                role=UserRole.REPORTER,
                is_active=True,
                mysuka_user_id=sub,
                auth_source="mysuka",
                status="active",
            )
            db_session.add(winner)
            original_commit()
            auth_users.add(winner_auth_id)
            injected_conflict = True
            raise IntegrityError("concurrent profile insert", {}, Exception("unique conflict"))
        original_commit()

    with patch.object(sso_service, "get_supabase_admin_client", return_value=fake_admin_sb), patch.object(
        db_session, "commit", side_effect=commit_with_competing_login
    ):
        profile = provision_or_get_sso_profile(
            db_session,
            sub,
            {"name": "First Login", "status": "active"},
            settings,
        )
        repeated = provision_or_get_sso_profile(
            db_session,
            sub,
            {"name": "First Login", "status": "active"},
            settings,
        )

    profiles = list(db_session.scalars(select(Profile).where(Profile.mysuka_user_id == sub)))
    assert injected_conflict
    assert profile.id == winner_auth_id
    assert repeated.id == winner_auth_id
    assert len(profiles) == 1
    assert auth_users == {winner_auth_id}
    assert deleted_users == [candidate_auth_id]


def test_jit_provisioning_queues_review_on_existing_local_email_match(db_session):
    settings = _sso_settings()
    local_profile = Profile(
        id=uuid4(),
        full_name="Local Admin",
        role=UserRole.ADMIN,
        email="admin@uin-suka.ac.id",
        auth_source="local",
    )
    db_session.add(local_profile)
    db_session.commit()

    with pytest.raises(SsoError) as exc_info:
        provision_or_get_sso_profile(
            db_session,
            uuid4(),
            {"name": "Admin", "email": "admin@uin-suka.ac.id", "status": "active"},
            settings,
        )
    assert exc_info.value.status_code == 409
    reviews = list(db_session.scalars(select(AccountLinkReview)))
    assert len(reviews) == 1
    assert reviews[0].status == "pending"


def test_full_sso_callback_session_csrf_and_backchannel_logout(db_session, caplog):
    caplog.set_level(logging.DEBUG, logger="app")
    settings = _sso_settings()
    sub = uuid4()
    auth_uid = uuid4()
    handoff_jwt = _sign_jwt(_valid_handoff_claims(sub=str(sub)))

    fake_admin_sb = SimpleNamespace(
        auth=SimpleNamespace(
            admin=SimpleNamespace(
                create_user=lambda payload: SimpleNamespace(user=SimpleNamespace(id=str(auth_uid))),
                delete_user=lambda uid: None,
            )
        )
    )
    jwks_resp = SimpleNamespace(status_code=200, json=_test_jwks, raise_for_status=lambda: None)
    exchange_resp = SimpleNamespace(
        status_code=200,
        json=lambda: {"token_type": "Bearer", "access_token": handoff_jwt, "expires_in": 60},
    )

    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)

    with patch.object(sso_route, "get_settings", return_value=settings), patch.object(
        core_auth, "get_settings", return_value=settings
    ), patch.object(auth_route, "get_settings", return_value=settings), patch.object(
        sso_service, "get_supabase_admin_client", return_value=fake_admin_sb
    ), patch("app.services.sso.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.get.return_value = jwks_resp
        mock_http.return_value.__enter__.return_value.post.return_value = exchange_resp

        # 1. Start SSO login
        login_resp = client.get("/campusfix/sso/login", follow_redirects=False)
        assert login_resp.status_code == 302
        location = login_resp.headers["location"]
        assert "app=campusfix" in location
        tx = db_session.scalar(select(SsoTransaction))
        assert tx is not None

        # 2. Callback with valid state & browser cookie
        authorization_code = "test-authorization-code"
        cb_resp = client.get(
            f"/campusfix/sso-callback?code={authorization_code}&state={tx.state}",
            follow_redirects=False,
        )
        assert cb_resp.status_code == 302
        assert cb_resp.headers["location"] == "/campusfix/dashboard"
        assert settings.session_cookie_name in client.cookies
        raw_session_cookie = client.cookies.get(settings.session_cookie_name)
        assert raw_session_cookie
        csrf_cookie = client.cookies.get(settings.csrf_cookie_name)
        assert csrf_cookie

        # 3. Reusing the same state is rejected
        replay_cb = client.get(
            f"/campusfix/sso-callback?code=one-time-code&state={tx.state}",
            follow_redirects=False,
        )
        assert replay_cb.status_code == 400

        # 4. /api/auth/me works via cookie and does NOT extend idle timer
        sess_before = db_session.scalar(select(UserSession))
        last_act_before = sess_before.last_activity_at
        me_resp = client.get("/api/auth/me")
        assert me_resp.status_code == 200
        me_data = me_resp.json()
        assert me_data["auth_source"] == "mysuka"
        assert me_data["role"] == "reporter"
        db_session.refresh(sess_before)
        assert sess_before.last_activity_at == last_act_before

        # 5. Unsafe POST without CSRF header fails with 403
        no_csrf = client.post("/api/auth/logout")
        assert no_csrf.status_code == 403

        # 6. Back-channel logout revokes SSO session idempotently
        logout_claims = {
            "iss": "https://mysuka.web.id",
            "aud": "campusfix",
            "sub": str(sub),
            "sid": "central-sid-1",
            "iat": int(time.time()),
            "exp": int(time.time()) + 60,
            "jti": str(uuid4()),
            "typ": "mysuka_backchannel_logout",
        }
        logout_jwt = _sign_jwt(logout_claims)
        bc1 = client.post("/campusfix/sso/backchannel-logout", json={"logout_token": logout_jwt})
        assert bc1.status_code == 200
        assert bc1.json()["revoked"] == 1

        bc2 = client.post("/campusfix/sso/backchannel-logout", json={"logout_token": logout_jwt})
        assert bc2.status_code == 200
        assert bc2.json()["idempotent"] is True

        # 7. Revoked session gets 401 on protected API
        assert client.get("/api/reports/me").status_code == 401

        sensitive_values = (
            authorization_code,
            tx.code_verifier,
            handoff_jwt,
            logout_jwt,
            settings.mysuka_client_secret,
            raw_session_cookie,
        )
        captured_logs = "\n".join(
            record.getMessage()
            for record in caplog.records
            if record.name.startswith("app.")
        )
        for sensitive_value in sensitive_values:
            assert sensitive_value not in captured_logs


def test_central_status_inactive_revokes_session(db_session):
    settings = _sso_settings(mysuka_status_url="https://mysuka.web.id/api/sso/status")
    profile = Profile(
        id=uuid4(),
        full_name="SSO User",
        role=UserRole.REPORTER,
        is_active=True,
        mysuka_user_id=uuid4(),
        auth_source="mysuka",
        status="active",
    )
    db_session.add(profile)
    db_session.commit()

    raw_token, sess = create_user_session(
        db_session,
        profile_id=profile.id,
        auth_source="mysuka",
        settings=settings,
        mysuka_sub=profile.mysuka_user_id,
        mysuka_sid="sid-expired",
    )
    # Force central check to be stale
    sess.last_central_check_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db_session.commit()

    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    client.cookies.set(settings.session_cookie_name, raw_token)

    with patch.object(core_auth, "get_settings", return_value=settings), patch.object(
        core_auth, "check_central_session_status", return_value=False
    ):
        resp = client.get("/api/reports/me")
    assert resp.status_code == 401
    db_session.refresh(sess)
    assert sess.revoked_at is not None


def test_register_disabled_and_local_allowlist_enforced(db_session):
    settings = _sso_settings(
        disable_public_register=True,
        local_login_allowed_emails="ops-admin@kampus.ac.id",
    )
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)

    with patch.object(auth_route, "get_settings", return_value=settings):
        reg_resp = client.post(
            "/api/auth/register",
            json={"nama": "Mhs", "email": "mhs@kampus.ac.id", "password": "password123"},
        )
        assert reg_resp.status_code == 410

        login_resp = client.post(
            "/api/auth/login",
            json={"email": "mhs@kampus.ac.id", "password": "password123"},
        )
        assert login_resp.status_code == 403
