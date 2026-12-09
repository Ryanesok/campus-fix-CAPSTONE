"""Add shared central-status retry timestamp to sessions.

Revision ID: 007_central_attempt_throttle
Revises: 006_link_reconciliation
"""

from alembic import op
import sqlalchemy as sa


revision = "007_central_attempt_throttle"
down_revision = "006_link_reconciliation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sessions",
        sa.Column("last_central_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("sessions", "last_central_attempt_at")
