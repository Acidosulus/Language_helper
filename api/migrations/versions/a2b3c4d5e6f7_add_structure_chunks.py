"""add structure_chunks toggle to user preferences

Revision ID: a2b3c4d5e6f7
Revises: f1a2b3c4d5e6
Create Date: 2026-11-29 02:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a2b3c4d5e6f7"
down_revision: Union[str, None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column(
            "structure_chunks",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    # Раньше «Смысловые группы» были отдельным режимом отображения. Теперь это
    # независимая галочка: переносим старый выбор в неё, а режим сбрасываем.
    op.execute(
        "UPDATE user_preferences SET structure_chunks = true "
        "WHERE structure_display = 'chunks'"
    )
    op.execute(
        "UPDATE user_preferences SET structure_display = NULL "
        "WHERE structure_display = 'chunks'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE user_preferences SET structure_display = 'chunks' "
        "WHERE structure_chunks = true"
    )
    op.drop_column("user_preferences", "structure_chunks")
