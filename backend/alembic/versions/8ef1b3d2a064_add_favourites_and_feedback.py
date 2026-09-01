"""add favourites and feedback

Revision ID: 8ef1b3d2a064
Revises: 42a7c9e15b31
Create Date: 2026-09-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8ef1b3d2a064"
down_revision: Union[str, Sequence[str], None] = "42a7c9e15b31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "medicine_favourites",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("medicine_ingredient", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "medicine_ingredient",
            name="uq_medicine_favourites_user_ingredient",
        ),
    )
    op.create_index(
        "ix_medicine_favourites_user_id",
        "medicine_favourites",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_medicine_favourites_medicine_ingredient",
        "medicine_favourites",
        ["medicine_ingredient"],
        unique=False,
    )

    op.create_table(
        "feedback",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default="pending", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "category IN ('general', 'medicine_data', 'ai_response', 'map_result', 'technical')",
            name="ck_feedback_category_supported",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'in_progress', 'resolved')",
            name="ck_feedback_status_supported",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_feedback_user_id", "feedback", ["user_id"], unique=False)
    op.create_index("ix_feedback_category", "feedback", ["category"], unique=False)
    op.create_index("ix_feedback_status", "feedback", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_feedback_status", table_name="feedback")
    op.drop_index("ix_feedback_category", table_name="feedback")
    op.drop_index("ix_feedback_user_id", table_name="feedback")
    op.drop_table("feedback")
    op.drop_index(
        "ix_medicine_favourites_medicine_ingredient",
        table_name="medicine_favourites",
    )
    op.drop_index("ix_medicine_favourites_user_id", table_name="medicine_favourites")
    op.drop_table("medicine_favourites")
