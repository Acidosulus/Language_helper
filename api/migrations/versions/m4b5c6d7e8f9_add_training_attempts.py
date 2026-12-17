"""add training attempts and morphology input mode

Revision ID: m4b5c6d7e8f9
Revises: l3a4b5c6d7e8
Create Date: 2026-12-18 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "m4b5c6d7e8f9"
down_revision: Union[str, None] = "l3a4b5c6d7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "training_attempts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "section",
            sa.Text(),
            nullable=False,
            server_default="morphology",
        ),
        sa.Column("word", sa.Text(), nullable=False),
        sa.Column(
            "user_answer",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "correct_answer",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("correct_percent", sa.Float(), nullable=False),
        sa.Column("grade", sa.Integer(), nullable=False),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.user_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_training_attempts_user_created",
        "training_attempts",
        ["user_id", "created_at"],
    )
    op.add_column(
        "user_preferences",
        sa.Column("web_morphology_input_mode", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("user_preferences", "web_morphology_input_mode")
    op.drop_index(
        "ix_training_attempts_user_created", table_name="training_attempts"
    )
    op.drop_table("training_attempts")
