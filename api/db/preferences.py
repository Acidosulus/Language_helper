"""Пользовательские настройки разбора (модель spaCy и способ отображения)."""

from dataclasses import dataclass
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db import models


@dataclass
class StructurePreferences:
    model: Optional[str]
    display: Optional[str]


async def get_preferences(
    db: AsyncSession, user_id: int
) -> StructurePreferences:
    result = await db.execute(
        select(models.UserPreference).where(
            models.UserPreference.user_id == user_id
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        return StructurePreferences(model=None, display=None)
    return StructurePreferences(
        model=row.structure_model, display=row.structure_display
    )


async def save_preferences(
    db: AsyncSession,
    user_id: int,
    *,
    model: Optional[str],
    display: Optional[str],
) -> StructurePreferences:
    stmt = insert(models.UserPreference).values(
        user_id=user_id,
        structure_model=model,
        structure_display=display,
    )
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["user_id"],
            set_={
                "structure_model": stmt.excluded.structure_model,
                "structure_display": stmt.excluded.structure_display,
                "updated_at": func.now(),
            },
        )
    )
    return StructurePreferences(model=model, display=display)
