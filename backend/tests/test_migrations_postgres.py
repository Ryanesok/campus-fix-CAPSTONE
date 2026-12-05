"""Opt-in PostgreSQL migration regression test.

The test uses a fresh, disposable local database only. Migrations 001-004 run
unchanged by supplying the minimal auth/storage schemas, helper functions, and
authenticated role that Supabase normally provides. The auth.users stub also
includes raw_user_meta_data because migration 002's trigger reads that field.
The test compares policy definitions across 005/006/007 but does not exercise
Supabase authorization or Storage behavior.
"""
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url


BACKEND_DIR = Path(__file__).resolve().parents[1]


def _run_alembic(database_url: str, *args: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        pytest.fail(
            f"Alembic {' '.join(args)} failed.\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )


def _read_policies(connection):
    return connection.execute(
        text(
            """
            SELECT schemaname, tablename, policyname, permissive, roles, cmd, qual, with_check
            FROM pg_policies
            WHERE schemaname IN ('public', 'storage')
            ORDER BY schemaname, tablename, policyname
            """
        )
    ).all()


def test_postgres_migration_upgrade_downgrade_and_reupgrade():
    raw_url = os.getenv("MIGRATION_TEST_DATABASE_URL")
    if not raw_url:
        pytest.skip("Set MIGRATION_TEST_DATABASE_URL to opt in to the local PostgreSQL migration test.")

    url = make_url(raw_url)
    if url.drivername.split("+", 1)[0] not in {"postgres", "postgresql"}:
        pytest.fail("MIGRATION_TEST_DATABASE_URL must use PostgreSQL.")
    if url.host not in {"localhost", "127.0.0.1"}:
        pytest.fail(
            "Refusing migration test: MIGRATION_TEST_DATABASE_URL host must be localhost or 127.0.0.1."
        )
    if not url.database or "test" not in url.database.lower():
        pytest.fail(
            "Refusing migration test: database name must contain 'test' to confirm it is disposable."
        )

    engine = create_engine(url)
    auth_schema_created = False
    storage_schema_created = False
    authenticated_role_created = False
    migration_started = False
    try:
        with engine.connect() as connection:
            inspector = inspect(connection)
            existing_schemas = set(inspector.get_schema_names())
            existing_tables = {
                name
                for name in ("alembic_version", "profiles", "reports")
                if inspector.has_table(name, schema="public")
            }
            if existing_tables or {"auth", "storage"} & existing_schemas:
                pytest.fail(
                    "Refusing migration test: use a fresh, disposable PostgreSQL test database "
                    "without public migration tables or auth/storage schemas."
                )

        with engine.begin() as connection:
            connection.execute(text("CREATE SCHEMA auth"))
            auth_schema_created = True
            connection.execute(text("CREATE SCHEMA storage"))
            storage_schema_created = True
            role_exists = connection.scalar(
                text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated')")
            )
            if not role_exists:
                connection.execute(text("CREATE ROLE authenticated"))
                authenticated_role_created = True
            connection.execute(
                text(
                    """
                    CREATE TABLE auth.users (
                        id uuid PRIMARY KEY,
                        email text,
                        raw_user_meta_data jsonb NOT NULL DEFAULT '{}'::jsonb
                    )
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE FUNCTION auth.uid() RETURNS uuid
                    LANGUAGE sql STABLE AS $$ SELECT NULL::uuid $$
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE storage.objects (
                        bucket_id text NOT NULL,
                        name text NOT NULL
                    )
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE FUNCTION storage.foldername(object_name text) RETURNS text[]
                    LANGUAGE sql IMMUTABLE AS $$
                        SELECT string_to_array(object_name, '/')
                    $$
                    """
                )
            )

        migration_started = True
        _run_alembic(raw_url, "upgrade", "005_sso_foundation")
        with engine.connect() as connection:
            policies_at_005 = _read_policies(connection)

        profile_ids = [uuid4(), uuid4()]
        duplicate_sub = uuid4()
        oldest_review_id, newer_review_id = uuid4(), uuid4()
        report_rows = [
            (uuid4(), profile_ids[0], f"{profile_ids[0]}/first-photo.jpg"),
            (uuid4(), profile_ids[1], f"{profile_ids[1]}/second-photo.webp"),
        ]
        with engine.begin() as connection:
            for profile_id, email in zip(
                profile_ids,
                ("FIRST.USER@EXAMPLE.TEST", "SECOND.USER@EXAMPLE.TEST"),
                strict=True,
            ):
                connection.execute(
                    text("INSERT INTO auth.users (id, email) VALUES (:id, :email)"),
                    {"id": profile_id, "email": email},
                )
                connection.execute(
                    text(
                        """
                        UPDATE public.profiles
                        SET email = NULL, full_name = 'Migration test user'
                        WHERE id = :id
                        """
                    ),
                    {"id": profile_id},
                )
            for report_id, reporter_id, photo_path in report_rows:
                connection.execute(
                    text(
                        """
                        INSERT INTO public.reports
                            (id, reporter_id, photo_path, location, description, final_category)
                        VALUES
                            (:id, :reporter_id, :photo_path, 'Test location', 'Test report', 'AC')
                        """
                    ),
                    {
                        "id": report_id,
                        "reporter_id": reporter_id,
                        "photo_path": photo_path,
                    },
                )
            for review_id, created_at in (
                (oldest_review_id, "2026-01-01T00:00:00+00:00"),
                (newer_review_id, "2026-01-02T00:00:00+00:00"),
            ):
                connection.execute(
                    text(
                        """
                        INSERT INTO public.account_link_reviews
                            (id, mysuka_sub, candidate_email, reason, status, created_at)
                        VALUES
                            (:id, :sub, 'candidate@example.test', 'migration test',
                             'pending', CAST(:created_at AS timestamptz))
                        """
                    ),
                    {"id": review_id, "sub": duplicate_sub, "created_at": created_at},
                )

        _run_alembic(raw_url, "upgrade", "head")

        with engine.connect() as connection:
            emails = dict(
                connection.execute(
                    text(
                        "SELECT id, email FROM public.profiles "
                        "WHERE id IN (:id_one, :id_two)"
                    ),
                    {"id_one": profile_ids[0], "id_two": profile_ids[1]},
                ).all()
            )
            assert emails == {
                profile_ids[0]: "first.user@example.test",
                profile_ids[1]: "second.user@example.test",
            }
            remaining_reviews = connection.execute(
                text(
                    """
                    SELECT id FROM public.account_link_reviews
                    WHERE mysuka_sub = :sub AND status = 'pending'
                    """
                ),
                {"sub": duplicate_sub},
            ).scalars().all()
            assert remaining_reviews == [oldest_review_id]

            current_inspector = inspect(connection)
            profile_indexes = {item["name"] for item in current_inspector.get_indexes("profiles")}
            review_indexes = {
                item["name"] for item in current_inspector.get_indexes("account_link_reviews")
            }
            session_columns = {
                item["name"] for item in current_inspector.get_columns("sessions")
            }
            assert "ix_profiles_email" in profile_indexes
            assert "ux_account_link_reviews_pending_sub" in review_indexes
            assert "last_central_attempt_at" in session_columns
            assert _read_policies(connection) == policies_at_005
            report_photos = connection.execute(
                text("SELECT id, photo_path FROM public.reports ORDER BY id")
            ).all()
            assert report_photos == sorted(
                [(report_id, photo_path) for report_id, _, photo_path in report_rows]
            )

        _run_alembic(raw_url, "downgrade", "005_sso_foundation")

        with engine.connect() as connection:
            current_inspector = inspect(connection)
            profile_indexes = {item["name"] for item in current_inspector.get_indexes("profiles")}
            review_indexes = {
                item["name"] for item in current_inspector.get_indexes("account_link_reviews")
            }
            session_columns = {
                item["name"] for item in current_inspector.get_columns("sessions")
            }
            assert "ix_profiles_email" not in profile_indexes
            assert "ux_account_link_reviews_pending_sub" not in review_indexes
            assert "last_central_attempt_at" not in session_columns
            assert _read_policies(connection) == policies_at_005
            assert connection.scalar(
                text("SELECT email FROM public.profiles WHERE id = :id"),
                {"id": profile_ids[0]},
            ) == "first.user@example.test"
            assert connection.execute(
                text("SELECT id, photo_path FROM public.reports ORDER BY id")
            ).all() == sorted(
                [(report_id, photo_path) for report_id, _, photo_path in report_rows]
            )

        _run_alembic(raw_url, "upgrade", "head")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM public.alembic_version")) == (
                "007_central_attempt_throttle"
            )
    finally:
        if migration_started:
            _run_alembic(raw_url, "downgrade", "base")
        with engine.begin() as connection:
            if storage_schema_created:
                connection.execute(text("DROP SCHEMA storage CASCADE"))
            if auth_schema_created:
                connection.execute(text("DROP SCHEMA auth CASCADE"))
            if authenticated_role_created:
                connection.execute(text("DROP ROLE authenticated"))
        engine.dispose()
