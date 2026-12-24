"""add web russian dialogues preference

Revision ID: q8d9e0f1a2b3
Revises: p7c8d9e0f1a2
Create Date: 2026-12-24 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "q8d9e0f1a2b3"
down_revision: Union[str, None] = "p7c8d9e0f1a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_russian_dialogues",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("user_preferences", "web_russian_dialogues")
