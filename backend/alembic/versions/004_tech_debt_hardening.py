"""Add profile is_active, report status audit columns, and restrict report cascade delete.

Revision ID: 004_tech_debt_hardening
Revises: 003_add_admin_note
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "004_tech_debt_hardening"
down_revision = "003_add_admin_note"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "profiles",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "reports",
        sa.Column("status_changed_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "reports",
        sa.Column("status_changed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_reports_status_changed_by_profiles",
        "reports",
        "profiles",
        ["status_changed_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.drop_constraint("reports_reporter_id_fkey", "reports", type_="foreignkey")
    op.create_foreign_key(
        "reports_reporter_id_fkey",
        "reports",
        "profiles",
        ["reporter_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("reports_reporter_id_fkey", "reports", type_="foreignkey")
    op.create_foreign_key(
        "reports_reporter_id_fkey",
        "reports",
        "profiles",
        ["reporter_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("fk_reports_status_changed_by_profiles", "reports", type_="foreignkey")
    op.drop_column("reports", "status_changed_at")
    op.drop_column("reports", "status_changed_by")
    op.drop_column("profiles", "is_active")
