"""Add My-SUKA SSO columns and session/transaction/replay/review tables.

Revision ID: 005_sso_foundation
Revises: 004_tech_debt_hardening
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "005_sso_foundation"
down_revision = "004_tech_debt_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("profiles", sa.Column("mysuka_user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column(
        "profiles",
        sa.Column("auth_source", sa.String(length=30), nullable=False, server_default="local"),
    )
    op.add_column("profiles", sa.Column("email", sa.String(length=320), nullable=True))
    op.add_column("profiles", sa.Column("nim_nip", sa.String(length=64), nullable=True))
    op.add_column("profiles", sa.Column("photo_url", sa.Text(), nullable=True))
    op.add_column(
        "profiles",
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
    )
    op.create_index(
        "ix_profiles_mysuka_user_id_unique",
        "profiles",
        ["mysuka_user_id"],
        unique=True,
        postgresql_where=sa.text("mysuka_user_id IS NOT NULL"),
    )

    op.create_table(
        "sso_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("state", sa.String(length=128), nullable=False),
        sa.Column("code_verifier", sa.String(length=256), nullable=False),
        sa.Column("browser_token_hash", sa.String(length=64), nullable=False),
        sa.Column("return_to", sa.String(length=512), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state"),
    )
    op.create_index("ix_sso_transactions_state", "sso_transactions", ["state"])

    op.create_table(
        "sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_token_hash", sa.String(length=64), nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("auth_source", sa.String(length=30), nullable=False, server_default="local"),
        sa.Column("mysuka_sub", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("mysuka_sid", sa.String(length=128), nullable=True),
        sa.Column("csrf_token", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("absolute_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_central_check_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_token_hash"),
    )
    op.create_index("ix_sessions_session_token_hash", "sessions", ["session_token_hash"])
    op.create_index("ix_sessions_profile_id", "sessions", ["profile_id"])
    op.create_index("ix_sessions_mysuka_sub", "sessions", ["mysuka_sub"])
    op.create_index("ix_sessions_mysuka_sid", "sessions", ["mysuka_sid"])

    op.create_table(
        "sso_replay_jtis",
        sa.Column("jti", sa.String(length=128), nullable=False),
        sa.Column("token_type", sa.String(length=50), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("jti"),
    )
    op.create_index("ix_sso_replay_jtis_expires_at", "sso_replay_jtis", ["expires_at"])

    op.create_table(
        "account_link_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mysuka_sub", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_email", sa.String(length=320), nullable=True),
        sa.Column("candidate_nim_nip", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("resolved_profile_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["resolved_profile_id"], ["profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_account_link_reviews_mysuka_sub", "account_link_reviews", ["mysuka_sub"])


def downgrade() -> None:
    op.drop_index("ix_account_link_reviews_mysuka_sub", table_name="account_link_reviews")
    op.drop_table("account_link_reviews")
    op.drop_index("ix_sso_replay_jtis_expires_at", table_name="sso_replay_jtis")
    op.drop_table("sso_replay_jtis")
    op.drop_index("ix_sessions_mysuka_sid", table_name="sessions")
    op.drop_index("ix_sessions_mysuka_sub", table_name="sessions")
    op.drop_index("ix_sessions_profile_id", table_name="sessions")
    op.drop_index("ix_sessions_session_token_hash", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index("ix_sso_transactions_state", table_name="sso_transactions")
    op.drop_table("sso_transactions")
    op.drop_index("ix_profiles_mysuka_user_id_unique", table_name="profiles")
    op.drop_column("profiles", "status")
    op.drop_column("profiles", "photo_url")
    op.drop_column("profiles", "nim_nip")
    op.drop_column("profiles", "email")
    op.drop_column("profiles", "auth_source")
    op.drop_column("profiles", "mysuka_user_id")
