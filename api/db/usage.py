"""Журнал операций пользователя и агрегация статистики/хранилища."""

import logging
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from db import models

log = logging.getLogger(__name__)

KIND_LABELS = {
    "structure": "Синтаксический разбор",
    "translation": "Перевод предложений",
    "phrase_translation": "Перевод фраз",
    "explanation": "Объяснение (LLM)",
    "morphology": "Морфология (тренировка)",
}


async def record(
    db: AsyncSession,
    user_id: int,
    kind: str,
    *,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    duration_ms: int = 0,
    input_tokens: int = 0,
    output_tokens: int = 0,
    reasoning_tokens: int = 0,
) -> None:
    """Пишет одну запись в журнал. Не должна ломать основной запрос."""
    try:
        db.add(
            models.UserUsageLog(
                user_id=user_id,
                kind=kind,
                provider=provider,
                model=model,
                duration_ms=max(0, int(duration_ms or 0)),
                input_tokens=max(0, int(input_tokens or 0)),
                output_tokens=max(0, int(output_tokens or 0)),
                reasoning_tokens=max(0, int(reasoning_tokens or 0)),
            )
        )
        await db.flush()
    except Exception as exc:  # noqa: BLE001 - журнал не должен ломать запрос
        log.warning("usage log failed: %s", exc)


def _kind_row(row) -> dict[str, Any]:
    kind, count, duration, inp, outp, reas = row
    inp = int(inp or 0)
    outp = int(outp or 0)
    reas = int(reas or 0)
    return {
        "kind": kind,
        "label": KIND_LABELS.get(kind, kind),
        "count": int(count or 0),
        "duration_ms": int(duration or 0),
        "input_tokens": inp,
        "output_tokens": outp,
        "reasoning_tokens": reas,
        "total_tokens": inp + outp + reas,
    }


async def get_usage_summary(
    db: AsyncSession, user_id: int, days: int = 30
) -> dict[str, Any]:
    """Агрегаты журнала за последние ``days`` дней."""
    since = datetime.utcnow() - timedelta(days=days)
    U = models.UserUsageLog
    where = (U.user_id == user_id, U.created_at >= since)

    by_kind_stmt = (
        select(
            U.kind,
            func.count(U.id),
            func.coalesce(func.sum(U.duration_ms), 0),
            func.coalesce(func.sum(U.input_tokens), 0),
            func.coalesce(func.sum(U.output_tokens), 0),
            func.coalesce(func.sum(U.reasoning_tokens), 0),
        )
        .where(*where)
        .group_by(U.kind)
        .order_by(func.coalesce(func.sum(U.duration_ms), 0).desc())
    )
    by_kind = [_kind_row(row) for row in (await db.execute(by_kind_stmt)).all()]

    by_model_stmt = (
        select(
            U.kind,
            U.provider,
            U.model,
            func.count(U.id),
            func.coalesce(func.sum(U.duration_ms), 0),
            func.coalesce(func.sum(U.input_tokens), 0),
            func.coalesce(func.sum(U.output_tokens), 0),
            func.coalesce(func.sum(U.reasoning_tokens), 0),
        )
        .where(*where)
        .group_by(U.kind, U.provider, U.model)
        .order_by(func.coalesce(func.sum(U.duration_ms), 0).desc())
    )
    by_model = []
    for kind, provider, model, count, duration, inp, outp, reas in (
        await db.execute(by_model_stmt)
    ).all():
        by_model.append(
            {
                "kind": kind,
                "label": KIND_LABELS.get(kind, kind),
                "provider": provider,
                "model": model,
                "count": int(count or 0),
                "duration_ms": int(duration or 0),
                "total_tokens": int((inp or 0) + (outp or 0) + (reas or 0)),
            }
        )

    daily_stmt = (
        select(
            func.date_trunc("day", U.created_at).label("day"),
            U.kind,
            func.count(U.id),
            func.coalesce(func.sum(U.duration_ms), 0),
            func.coalesce(func.sum(U.input_tokens), 0),
            func.coalesce(func.sum(U.output_tokens), 0),
            func.coalesce(func.sum(U.reasoning_tokens), 0),
        )
        .where(*where)
        .group_by("day", U.kind)
        .order_by("day")
    )
    daily = []
    for day, kind, count, duration, inp, outp, reas in (
        await db.execute(daily_stmt)
    ).all():
        daily.append(
            {
                "date": day.strftime("%Y-%m-%d") if day else None,
                "kind": kind,
                "label": KIND_LABELS.get(kind, kind),
                "count": int(count or 0),
                "duration_ms": int(duration or 0),
                "total_tokens": int((inp or 0) + (outp or 0) + (reas or 0)),
            }
        )

    overall = {
        "count": sum(item["count"] for item in by_kind),
        "duration_ms": sum(item["duration_ms"] for item in by_kind),
        "input_tokens": sum(item["input_tokens"] for item in by_kind),
        "output_tokens": sum(item["output_tokens"] for item in by_kind),
        "reasoning_tokens": sum(item["reasoning_tokens"] for item in by_kind),
        "total_tokens": sum(item["total_tokens"] for item in by_kind),
    }

    return {
        "days": days,
        "overall": overall,
        "by_kind": by_kind,
        "by_model": by_model,
        "daily": daily,
    }


# SQL для оценки занятого места. pg_column_size(t) — размер строки на диске;
# для аудио берём octet_length, иначе TOAST-указатель скрыл бы реальный объём.
_STORAGE_QUERIES: list[tuple[str, list[str]]] = [
    (
        "Аккаунт",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM users t WHERE t.user_id = :uid"],
    ),
    (
        "Книги",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM books t WHERE t.user_id = :uid"],
    ),
    (
        "Предложения",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM sentences t JOIN books b ON b.id_book = t.id_book "
         "WHERE b.user_id = :uid"],
    ),
    (
        "Переводы предложений",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM sentence_translations t "
         "JOIN sentences s ON s.id_sentence = t.sentence_id "
         "JOIN books b ON b.id_book = s.id_book WHERE b.user_id = :uid"],
    ),
    (
        "Переводы фраз",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM phrase_translations t "
         "JOIN sentences s ON s.id_sentence = t.sentence_id "
         "JOIN books b ON b.id_book = s.id_book WHERE b.user_id = :uid"],
    ),
    (
        "Объяснения LLM",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM sentence_explanations t "
         "JOIN sentences s ON s.id_sentence = t.sentence_id "
         "JOIN books b ON b.id_book = s.id_book WHERE b.user_id = :uid"],
    ),
    (
        "Озвучка (mp3)",
        ["SELECT COALESCE(SUM(octet_length(t.content)),0), COUNT(*) "
         "FROM sentence_audio t "
         "JOIN sentences s ON s.id_sentence = t.sentence_id "
         "JOIN books b ON b.id_book = s.id_book WHERE b.user_id = :uid"],
    ),
    (
        "Слова",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM syllables t WHERE t.user_id = :uid"],
    ),
    (
        "Примеры слов",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM syllables_paragraphs t "
         "JOIN syllables s ON s.syllable_id = t.syllable_id "
         "WHERE s.user_id = :uid"],
    ),
    (
        "Фразы",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM phrases t WHERE t.user_id = :uid"],
    ),
    (
        "Журнал чтения",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM reading_journal t WHERE t.user_id = :uid"],
    ),
    (
        "Рабочий стол",
        [
            "SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
            "FROM hp_tiles t WHERE t.user_id = :uid",
            "SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
            "FROM hp_pages t WHERE t.user_id = :uid",
            "SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
            "FROM hp_page_rows t WHERE t.user_id = :uid",
            "SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
            "FROM hp_rows t WHERE t.user_id = :uid",
            "SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
            "FROM hp_row_tiles t WHERE t.user_id = :uid",
        ],
    ),
    (
        "Настройки",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM user_preferences t WHERE t.user_id = :uid"],
    ),
    (
        "Telegram",
        [
            "SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
            "FROM telegram_links t WHERE t.user_id = :uid",
            "SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
            "FROM telegram_link_codes t WHERE t.user_id = :uid",
        ],
    ),
    (
        "Журнал операций",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM user_usage_log t WHERE t.user_id = :uid"],
    ),
    (
        "Лог переходов",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM tile_click_log t WHERE t.user_id = :uid"],
    ),
    (
        "Лог поисковых запросов",
        ["SELECT COALESCE(SUM(pg_column_size(t)),0), COUNT(*) "
         "FROM search_query_log t WHERE t.user_id = :uid"],
    ),
]


async def get_storage_summary(
    db: AsyncSession, user_id: int
) -> dict[str, Any]:
    """Оценка занятого места по видам объектов (без индексов)."""
    items: list[dict[str, Any]] = []
    total_bytes = 0
    total_rows = 0
    for label, queries in _STORAGE_QUERIES:
        category_bytes = 0
        category_rows = 0
        for sql in queries:
            row = (await db.execute(text(sql), {"uid": user_id})).first()
            if row is not None:
                category_bytes += int(row[0] or 0)
                category_rows += int(row[1] or 0)
        items.append(
            {"category": label, "bytes": category_bytes, "rows": category_rows}
        )
        total_bytes += category_bytes
        total_rows += category_rows

    items.sort(key=lambda item: item["bytes"], reverse=True)
    return {
        "total_bytes": total_bytes,
        "total_rows": total_rows,
        "items": items,
    }
