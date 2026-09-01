"""add feedback handling fields

Revision ID: c19f0a7e2d54
Revises: 8ef1b3d2a064
Create Date: 2026-09-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c19f0a7e2d54"
down_revision: Union[str, Sequence[str], None] = "8ef1b3d2a064"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("feedback", sa.Column("handled_by_user_id", sa.UUID(), nullable=True))
    op.add_column("feedback", sa.Column("admin_response", sa.Text(), nullable=True))
    op.add_column(
        "feedback",
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_feedback_handled_by_user_id_users",
        "feedback",
        "users",
        ["handled_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_feedback_handled_by_user_id",
        "feedback",
        ["handled_by_user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_feedback_handled_by_user_id", table_name="feedback")
    op.drop_constraint(
        "fk_feedback_handled_by_user_id_users",
        "feedback",
        type_="foreignkey",
    )
    op.drop_column("feedback", "resolved_at")
    op.drop_column("feedback", "admin_response")
    op.drop_column("feedback", "handled_by_user_id")
