"""Backfill profiles.email, index it, and dedupe pending account link reviews.

Revision ID: 006_link_reconciliation
Revises: 005_sso_foundation
"""

from alembic import op


revision = "006_link_reconciliation"
down_revision = "005_sso_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Email lives in auth.users; copy it (lowercased) so SSO conflict detection can match.
    op.execute(
        """
        UPDATE public.profiles p
        SET email = lower(u.email)
        FROM auth.users u
        WHERE u.id = p.id
          AND p.email IS NULL
          AND u.email IS NOT NULL
        """
    )
    op.create_index("ix_profiles_email", "profiles", ["email"])

    # Keep only the oldest pending review per mysuka_sub before adding the unique index.
    op.execute(
        """
        DELETE FROM account_link_reviews a
        USING account_link_reviews b
        WHERE a.status = 'pending'
          AND b.status = 'pending'
          AND a.mysuka_sub = b.mysuka_sub
          AND (a.created_at, a.id) > (b.created_at, b.id)
        """
    )
    op.create_index(
        "ux_account_link_reviews_pending_sub",
        "account_link_reviews",
        ["mysuka_sub"],
        unique=True,
        postgresql_where="status = 'pending'",
    )


def downgrade() -> None:
    op.drop_index("ux_account_link_reviews_pending_sub", table_name="account_link_reviews")
    op.drop_index("ix_profiles_email", table_name="profiles")
    # The email backfill is intentionally not reverted; the column itself belongs to 005.
