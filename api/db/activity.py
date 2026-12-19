"""Журнал переходов по плиткам и поисковых запросов пользователя."""

import logging
from typing import Any, Optional

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db import models

log = logging.getLogger(__name__)

MAX_LIMIT = 500
HISTOGRAM_LIMIT = 50


def _like_pattern(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )
    return f"%{escaped}%"


async def record_tile_click(
    db: AsyncSession,
    user_id: int,
    *,
    url: str,
    tile_id: Optional[int] = None,
    tile_name: Optional[str] = None,
) -> bool:
    """Пишет переход по плитке. Не должна ломать основной запрос."""
    url = (url or "").strip()
    if not url:
        return False
    try:
        db.add(
            models.TileClickLog(
                user_id=user_id,
                tile_id=tile_id,
                tile_name=(tile_name or "").strip()[:255] or None,
                url=url,
            )
        )
        await db.flush()
        return True
    except Exception as exc:  # noqa: BLE001 - журнал не должен ломать запрос
        log.warning("tile click log failed: %s", exc)
        return False


async def record_search_query(
    db: AsyncSession,
    user_id: int,
    *,
    engine: str,
    query: str,
) -> bool:
    """Пишет поисковый запрос. Не должна ломать основной запрос."""
    engine = (engine or "").strip().lower()
    query = (query or "").strip()
    if not engine or not query:
        return False
    try:
        db.add(
            models.SearchQueryLog(
                user_id=user_id,
                engine=engine[:64],
                query=query,
            )
        )
        await db.flush()
        return True
    except Exception as exc:  # noqa: BLE001 - журнал не должен ломать запрос
        log.warning("search query log failed: %s", exc)
        return False


def _tile_row(row) -> dict[str, Any]:
    log_id, tile_id, tile_name, url, created_at = row
    return {
        "id": int(log_id),
        "tile_id": int(tile_id) if tile_id is not None else None,
        "tile_name": tile_name,
        "url": url,
        "created_at": created_at,
    }


async def get_tile_click_log(
    db: AsyncSession,
    user_id: int,
    *,
    q: Optional[str] = None,
    sort: str = "time",
    order: str = "desc",
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    T = models.TileClickLog
    filters = [T.user_id == user_id]
    q = (q or "").strip()
    if q:
        pattern = _like_pattern(q)
        filters.append(
            or_(
                T.url.ilike(pattern, escape="\\"),
                T.tile_name.ilike(pattern, escape="\\"),
            )
        )

    sort_columns = {
        "time": T.created_at,
        "url": T.url,
        "tile": func.coalesce(T.tile_name, ""),
    }
    sort_col = sort_columns.get(sort, T.created_at)
    ordered = sort_col.asc() if order == "asc" else sort_col.desc()

    limit = max(1, min(limit, MAX_LIMIT))
    offset = max(0, offset)

    total = (
        await db.execute(select(func.count(T.id)).where(*filters))
    ).scalar_one()

    rows = (
        await db.execute(
            select(T.id, T.tile_id, T.tile_name, T.url, T.created_at)
            .where(*filters)
            .order_by(ordered, T.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    items = [_tile_row(row) for row in rows]

    hist_rows = (
        await db.execute(
            select(T.url, func.count(T.id))
            .where(*filters)
            .group_by(T.url)
            .order_by(func.count(T.id).desc(), T.url.asc())
            .limit(HISTOGRAM_LIMIT)
        )
    ).all()
    histogram = [
        {"label": url, "count": int(count or 0)} for url, count in hist_rows
    ]

    return {
        "items": items,
        "total": int(total or 0),
        "histogram": histogram,
    }


async def clear_tile_click_log(db: AsyncSession, user_id: int) -> int:
    result = await db.execute(
        delete(models.TileClickLog).where(
            models.TileClickLog.user_id == user_id
        )
    )
    return int(result.rowcount or 0)


def _search_row(row) -> dict[str, Any]:
    log_id, engine, query, created_at = row
    return {
        "id": int(log_id),
        "engine": engine,
        "query": query,
        "created_at": created_at,
    }


async def get_search_query_log(
    db: AsyncSession,
    user_id: int,
    *,
    q: Optional[str] = None,
    engine: Optional[str] = None,
    sort: str = "time",
    order: str = "desc",
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    S = models.SearchQueryLog
    filters = [S.user_id == user_id]
    q = (q or "").strip()
    if q:
        pattern = _like_pattern(q)
        filters.append(
            or_(
                S.query.ilike(pattern, escape="\\"),
                S.engine.ilike(pattern, escape="\\"),
            )
        )
    engine = (engine or "").strip().lower()
    if engine:
        filters.append(S.engine == engine)

    sort_columns = {
        "time": S.created_at,
        "query": S.query,
        "engine": S.engine,
    }
    sort_col = sort_columns.get(sort, S.created_at)
    ordered = sort_col.asc() if order == "asc" else sort_col.desc()

    limit = max(1, min(limit, MAX_LIMIT))
    offset = max(0, offset)

    total = (
        await db.execute(select(func.count(S.id)).where(*filters))
    ).scalar_one()

    rows = (
        await db.execute(
            select(S.id, S.engine, S.query, S.created_at)
            .where(*filters)
            .order_by(ordered, S.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    items = [_search_row(row) for row in rows]

    hist_rows = (
        await db.execute(
            select(S.engine, func.count(S.id))
            .where(*filters)
            .group_by(S.engine)
            .order_by(func.count(S.id).desc(), S.engine.asc())
        )
    ).all()
    histogram = [
        {"label": engine_name, "count": int(count or 0)}
        for engine_name, count in hist_rows
    ]

    return {
        "items": items,
        "total": int(total or 0),
        "histogram": histogram,
    }


async def clear_search_query_log(db: AsyncSession, user_id: int) -> int:
    result = await db.execute(
        delete(models.SearchQueryLog).where(
            models.SearchQueryLog.user_id == user_id
        )
    )
    return int(result.rowcount or 0)
