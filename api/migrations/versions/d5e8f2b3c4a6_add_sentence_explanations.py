"""add sentence explanation cache

Revision ID: d5e8f2b3c4a6
Revises: c4d9e7a1f2b3
Create Date: 2026-11-28 14:40:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d5e8f2b3c4a6"
down_revision: Union[str, None] = "c4d9e7a1f2b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sentence_explanations",
        sa.Column("sentence_id", sa.Integer(), nullable=False),
        sa.Column("lang", sa.String(length=16), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["sentence_id"],
            ["sentences.id_sentence"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("sentence_id", "lang"),
    )


def downgrade() -> None:
    op.drop_table("sentence_explanations")
