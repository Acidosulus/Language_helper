"""add reading effects tuning preferences

Revision ID: i0d1e2f3a4b5
Revises: h9c0d1e2f3a4
Create Date: 2026-12-01 01:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "i0d1e2f3a4b5"
down_revision: Union[str, None] = "h9c0d1e2f3a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_sparkle_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("2"),
        ),
    )
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_sparkle_interval",
            sa.Float(),
            nullable=False,
            server_default=sa.text("5"),
        ),
    )
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_sparkle_duration",
            sa.Float(),
            nullable=False,
            server_default=sa.text("1.6"),
        ),
    )
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_sparkle_brightness",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("100"),
        ),
    )
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_hover_duration",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.45"),
        ),
    )
    op.add_column(
        "user_preferences",
        sa.Column(
            "web_hover_brightness",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("100"),
        ),
    )


def downgrade() -> None:
    op.drop_column("user_preferences", "web_hover_brightness")
    op.drop_column("user_preferences", "web_hover_duration")
    op.drop_column("user_preferences", "web_sparkle_brightness")
    op.drop_column("user_preferences", "web_sparkle_duration")
    op.drop_column("user_preferences", "web_sparkle_interval")
    op.drop_column("user_preferences", "web_sparkle_count")
