"""split reading effects into sparkles and hover

Revision ID: n5c6d7e8f9a0
Revises: m4b5c6d7e8f9
Create Date: 2026-12-19 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "n5c6d7e8f9a0"
down_revision: Union[str, None] = "m4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_reading_sparkles",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_reading_hover",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.execute(
        """
        UPDATE user_preferences
        SET web_reading_sparkles = web_reading_effects,
            web_reading_hover = web_reading_effects
        """
    )
    op.drop_column("user_preferences", "web_reading_effects")


def downgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_reading_effects",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.execute(
        """
        UPDATE user_preferences
        SET web_reading_effects = web_reading_sparkles
            OR web_reading_hover
        """
    )
    op.drop_column("user_preferences", "web_reading_hover")
    op.drop_column("user_preferences", "web_reading_sparkles")
