"""add separate telegram structure analysis preference

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-11-29 05:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d5e6f7a8b9c0"
down_revision: Union[str, None] = "c4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ANALYSIS_MODES = "('qtree', 'tree', 'table', 'table_full')"


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column("structure_analysis", sa.Text(), nullable=True),
    )
    # Раньше объяснение было частью режима отображения. Переносим его в
    # отдельную настройку, а отображение сбрасываем на значение по умолчанию.
    op.execute(
        "UPDATE user_preferences SET structure_analysis = structure_display "
        f"WHERE structure_display IN {_ANALYSIS_MODES}"
    )
    op.execute(
        "UPDATE user_preferences SET structure_display = NULL "
        f"WHERE structure_display IN {_ANALYSIS_MODES}"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE user_preferences SET structure_display = structure_analysis "
        "WHERE structure_analysis IS NOT NULL"
    )
    op.drop_column("user_preferences", "structure_analysis")
