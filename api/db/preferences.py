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
    chunks: bool = False
    analysis: Optional[str] = None
    # Отдельные настройки браузерного ридера.
    web_display: Optional[str] = None
    web_analysis: Optional[str] = None
    web_chunks: bool = False
    web_click_select: bool = False
    web_reading_effects: bool = False
    web_click_underline: bool = False
    # deepseek | opus (общая для бота и сайта)
    translation_model: Optional[str] = None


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
        return StructurePreferences(
            model=None, display=None, chunks=False, analysis=None,
            web_display=None, web_analysis=None, web_chunks=False,
            web_click_select=False, web_reading_effects=False,
            web_click_underline=False, translation_model=None,
        )
    return StructurePreferences(
        model=row.structure_model,
        display=row.structure_display,
        chunks=bool(row.structure_chunks),
        analysis=row.structure_analysis,
        web_display=row.web_structure_display,
        web_analysis=row.web_structure_analysis,
        web_chunks=bool(row.web_structure_chunks),
        web_click_select=bool(row.web_click_select),
        web_reading_effects=bool(row.web_reading_effects),
        web_click_underline=bool(row.web_click_underline),
        translation_model=row.translation_model,
    )


async def save_preferences(
    db: AsyncSession,
    user_id: int,
    *,
    model: Optional[str],
    display: Optional[str],
    chunks: bool = False,
    analysis: Optional[str] = None,
    web_display: Optional[str] = None,
    web_analysis: Optional[str] = None,
    web_chunks: bool = False,
    web_click_select: bool = False,
    web_reading_effects: bool = False,
    web_click_underline: bool = False,
    translation_model: Optional[str] = None,
) -> StructurePreferences:
    stmt = insert(models.UserPreference).values(
        user_id=user_id,
        structure_model=model,
        structure_display=display,
        structure_chunks=chunks,
        structure_analysis=analysis,
        web_structure_display=web_display,
        web_structure_analysis=web_analysis,
        web_structure_chunks=web_chunks,
        web_click_select=web_click_select,
        web_reading_effects=web_reading_effects,
        web_click_underline=web_click_underline,
        translation_model=translation_model,
    )
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["user_id"],
            set_={
                "structure_model": stmt.excluded.structure_model,
                "structure_display": stmt.excluded.structure_display,
                "structure_chunks": stmt.excluded.structure_chunks,
                "structure_analysis": stmt.excluded.structure_analysis,
                "web_structure_display": stmt.excluded.web_structure_display,
                "web_structure_analysis": stmt.excluded.web_structure_analysis,
                "web_structure_chunks": stmt.excluded.web_structure_chunks,
                "web_click_select": stmt.excluded.web_click_select,
                "web_reading_effects": stmt.excluded.web_reading_effects,
                "web_click_underline": stmt.excluded.web_click_underline,
                "translation_model": stmt.excluded.translation_model,
                "updated_at": func.now(),
            },
        )
    )
    return StructurePreferences(
        model=model,
        display=display,
        chunks=chunks,
        analysis=analysis,
        web_display=web_display,
        web_analysis=web_analysis,
        web_chunks=web_chunks,
        web_click_select=web_click_select,
        web_reading_effects=web_reading_effects,
        web_click_underline=web_click_underline,
        translation_model=translation_model,
    )
