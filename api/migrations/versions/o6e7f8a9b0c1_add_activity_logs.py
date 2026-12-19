"""add tile click and search query logs

Revision ID: o6e7f8a9b0c1
Revises: n5c6d7e8f9a0
Create Date: 2026-12-19 15:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "o6e7f8a9b0c1"
down_revision: Union[str, None] = "n5c6d7e8f9a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column(
            "log_tile_clicks",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "user_preferences",
        sa.Column(
            "log_search_queries",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    op.create_table(
        "tile_click_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("tile_id", sa.Integer(), nullable=True),
        sa.Column("tile_name", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=False),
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
        "ix_tile_click_log_user_created",
        "tile_click_log",
        ["user_id", "created_at"],
    )

    op.create_table(
        "search_query_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("engine", sa.Text(), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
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
        "ix_search_query_log_user_created",
        "search_query_log",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_search_query_log_user_created", table_name="search_query_log"
    )
    op.drop_table("search_query_log")
    op.drop_index("ix_tile_click_log_user_created", table_name="tile_click_log")
    op.drop_table("tile_click_log")
    op.drop_column("user_preferences", "log_search_queries")
    op.drop_column("user_preferences", "log_tile_clicks")
