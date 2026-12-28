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
    web_reading_sparkles: bool = False
    web_reading_hover: bool = False
    web_click_underline: bool = False
    web_click_tts: bool = False
    web_popup_word_tts: bool = False
    web_study_words_after_paragraph: bool = False
    web_russian_dialogues: bool = False
    # Тонкая настройка эффектов чтения.
    web_sparkle_count: int = 2
    web_sparkle_interval: float = 5.0
    web_sparkle_duration: float = 1.6
    web_sparkle_brightness: int = 100
    web_hover_duration: float = 0.45
    web_hover_brightness: int = 100
    # deepseek | opus (общая для бота и сайта)
    translation_model: Optional[str] = None
    # Slug выбранного словаря ("" — не использовать).
    web_dictionary: Optional[str] = None
    # boundary | fields — способ ввода морфем в тренировке.
    web_morphology_input_mode: Optional[str] = None
    # Журналирование переходов по плиткам и поисковых запросов.
    log_tile_clicks: bool = False
    log_search_queries: bool = False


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
            model=None,
            display=None,
            chunks=False,
            analysis=None,
            web_display=None,
            web_analysis=None,
            web_chunks=False,
            web_dictionary=None,
            web_click_select=False,
            web_reading_sparkles=False,
            web_reading_hover=False,
            web_click_underline=False,
            translation_model=None,
            web_morphology_input_mode=None,
            web_click_tts=False,
            web_popup_word_tts=False,
            web_study_words_after_paragraph=False,
            web_russian_dialogues=False,
            log_tile_clicks=False,
            log_search_queries=False,
        )
    return StructurePreferences(
        model=row.structure_model,
        display=row.structure_display,
        chunks=bool(row.structure_chunks),
        analysis=row.structure_analysis,
        web_display=row.web_structure_display,
        web_analysis=row.web_structure_analysis,
        web_chunks=bool(row.web_structure_chunks),
        web_dictionary=row.web_dictionary,
        web_click_select=bool(row.web_click_select),
        web_reading_sparkles=bool(row.web_reading_sparkles),
        web_reading_hover=bool(row.web_reading_hover),
        web_click_underline=bool(row.web_click_underline),
        web_click_tts=bool(row.web_click_tts),
        web_popup_word_tts=bool(row.web_popup_word_tts),
        web_study_words_after_paragraph=bool(
            row.web_study_words_after_paragraph
        ),
        web_russian_dialogues=bool(row.web_russian_dialogues),
        web_sparkle_count=int(row.web_sparkle_count),
        web_sparkle_interval=float(row.web_sparkle_interval),
        web_sparkle_duration=float(row.web_sparkle_duration),
        web_sparkle_brightness=int(row.web_sparkle_brightness),
        web_hover_duration=float(row.web_hover_duration),
        web_hover_brightness=int(row.web_hover_brightness),
        translation_model=row.translation_model,
        web_morphology_input_mode=row.web_morphology_input_mode,
        log_tile_clicks=bool(row.log_tile_clicks),
        log_search_queries=bool(row.log_search_queries),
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
    web_dictionary: Optional[str] = None,
    web_click_select: bool = False,
    web_reading_sparkles: bool = False,
    web_reading_hover: bool = False,
    web_click_underline: bool = False,
    web_click_tts: bool = False,
    web_popup_word_tts: bool = False,
    web_study_words_after_paragraph: bool = False,
    web_russian_dialogues: bool = False,
    web_sparkle_count: int = 2,
    web_sparkle_interval: float = 5.0,
    web_sparkle_duration: float = 1.6,
    web_sparkle_brightness: int = 100,
    web_hover_duration: float = 0.45,
    web_hover_brightness: int = 100,
    translation_model: Optional[str] = None,
    web_morphology_input_mode: Optional[str] = None,
    log_tile_clicks: bool = False,
    log_search_queries: bool = False,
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
        web_dictionary=web_dictionary,
        web_click_select=web_click_select,
        web_reading_sparkles=web_reading_sparkles,
        web_reading_hover=web_reading_hover,
        web_click_underline=web_click_underline,
        web_click_tts=web_click_tts,
        web_popup_word_tts=web_popup_word_tts,
        web_study_words_after_paragraph=web_study_words_after_paragraph,
        web_russian_dialogues=web_russian_dialogues,
        web_sparkle_count=web_sparkle_count,
        web_sparkle_interval=web_sparkle_interval,
        web_sparkle_duration=web_sparkle_duration,
        web_sparkle_brightness=web_sparkle_brightness,
        web_hover_duration=web_hover_duration,
        web_hover_brightness=web_hover_brightness,
        translation_model=translation_model,
        web_morphology_input_mode=web_morphology_input_mode,
        log_tile_clicks=log_tile_clicks,
        log_search_queries=log_search_queries,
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
                "web_dictionary": stmt.excluded.web_dictionary,
                "web_click_select": stmt.excluded.web_click_select,
                "web_reading_sparkles": stmt.excluded.web_reading_sparkles,
                "web_reading_hover": stmt.excluded.web_reading_hover,
                "web_click_underline": stmt.excluded.web_click_underline,
                "web_click_tts": stmt.excluded.web_click_tts,
                "web_popup_word_tts": stmt.excluded.web_popup_word_tts,
                "web_study_words_after_paragraph": (
                    stmt.excluded.web_study_words_after_paragraph
                ),
                "web_russian_dialogues": stmt.excluded.web_russian_dialogues,
                "web_sparkle_count": stmt.excluded.web_sparkle_count,
                "web_sparkle_interval": stmt.excluded.web_sparkle_interval,
                "web_sparkle_duration": stmt.excluded.web_sparkle_duration,
                "web_sparkle_brightness": stmt.excluded.web_sparkle_brightness,
                "web_hover_duration": stmt.excluded.web_hover_duration,
                "web_hover_brightness": stmt.excluded.web_hover_brightness,
                "translation_model": stmt.excluded.translation_model,
                "web_morphology_input_mode": (
                    stmt.excluded.web_morphology_input_mode
                ),
                "log_tile_clicks": stmt.excluded.log_tile_clicks,
                "log_search_queries": stmt.excluded.log_search_queries,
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
        web_dictionary=web_dictionary,
        web_click_select=web_click_select,
        web_reading_sparkles=web_reading_sparkles,
        web_reading_hover=web_reading_hover,
        web_click_underline=web_click_underline,
        web_click_tts=web_click_tts,
        web_popup_word_tts=web_popup_word_tts,
        web_study_words_after_paragraph=web_study_words_after_paragraph,
        web_russian_dialogues=web_russian_dialogues,
        web_sparkle_count=web_sparkle_count,
        web_sparkle_interval=web_sparkle_interval,
        web_sparkle_duration=web_sparkle_duration,
        web_sparkle_brightness=web_sparkle_brightness,
        web_hover_duration=web_hover_duration,
        web_hover_brightness=web_hover_brightness,
        translation_model=translation_model,
        web_morphology_input_mode=web_morphology_input_mode,
        log_tile_clicks=log_tile_clicks,
        log_search_queries=log_search_queries,
    )
