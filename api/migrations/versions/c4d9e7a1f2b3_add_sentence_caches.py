"""add sentence translation and audio caches

Revision ID: c4d9e7a1f2b3
Revises: 8f2c1d4a9b77
Create Date: 2026-11-28 13:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4d9e7a1f2b3"
down_revision: Union[str, None] = "8f2c1d4a9b77"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sentence_translations",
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
    op.create_table(
        "sentence_audio",
        sa.Column("sentence_id", sa.Integer(), nullable=False),
        sa.Column("lang", sa.String(length=16), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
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
    op.drop_table("sentence_audio")
    op.drop_table("sentence_translations")
