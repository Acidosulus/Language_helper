"""add book created_at

Revision ID: l3a4b5c6d7e8
Revises: k2f3a4b5c6d7
Create Date: 2026-12-16 14:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "l3a4b5c6d7e8"
down_revision: Union[str, None] = "k2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "books",
        sa.Column(
            "created_at",
            sa.TIMESTAMP(),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.execute(
        """
        UPDATE books b
        SET created_at = COALESCE(
            (
                SELECT MIN(rj.dt)
                FROM reading_journal rj
                WHERE rj.id_book = b.id_book
            ),
            b.dt,
            b.created_at
        )
        """
    )


def downgrade() -> None:
    op.drop_column("books", "created_at")
