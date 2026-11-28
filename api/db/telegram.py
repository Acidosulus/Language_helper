"""Связка аккаунта на сайте с аккаунтом Telegram.

Модуль содержит только работу с таблицами ``telegram_links`` и
``telegram_link_codes``. Чтение книг переиспользует ``db.books``, поэтому
прогресс в боте и на сайте общий.
"""

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from db import models, users

# Статусы подтверждения привязки.
LINK_OK = "ok"
LINK_CODE_NOT_FOUND = "code_not_found"
LINK_CODE_EXPIRED = "code_expired"
LINK_CODE_USED = "code_used"
LINK_TELEGRAM_BUSY = "telegram_busy"
LINK_USER_BUSY = "user_busy"


@dataclass
class LinkCodeResult:
    code: str
    expires_at: datetime


@dataclass
class ConfirmResult:
    status: str
    user_name: Optional[str] = None


def _utcnow() -> datetime:
    return datetime.utcnow()


async def create_link_code(
    db: AsyncSession, user_name: str, ttl_minutes: int = 10
) -> Optional[LinkCodeResult]:
    """Выдаёт новый одноразовый код, инвалидируя прежние коды пользователя."""
    user_id = await users.aget_user_id(db, user_name)
    if user_id is None:
        return None

    # Старые неиспользованные коды больше не нужны.
    await db.execute(
        delete(models.TelegramLinkCode).where(
            models.TelegramLinkCode.user_id == user_id,
            models.TelegramLinkCode.used_at.is_(None),
        )
    )

    code = secrets.token_urlsafe(8)
    expires_at = _utcnow() + timedelta(minutes=ttl_minutes)
    db.add(
        models.TelegramLinkCode(
            code=code,
            user_id=user_id,
            expires_at=expires_at,
        )
    )
    await db.flush()
    return LinkCodeResult(code=code, expires_at=expires_at)


async def get_link_by_user(
    db: AsyncSession, user_name: str
) -> Optional[models.TelegramLink]:
    result = await db.execute(
        select(models.TelegramLink)
        .join(models.User, models.TelegramLink.user_id == models.User.user_id)
        .where(models.User.name == user_name)
    )
    return result.scalar_one_or_none()


async def get_link_by_telegram_id(
    db: AsyncSession, telegram_user_id: int
) -> Optional[models.TelegramLink]:
    result = await db.execute(
        select(models.TelegramLink).where(
            models.TelegramLink.telegram_user_id == telegram_user_id
        )
    )
    return result.scalar_one_or_none()


async def get_user_name_by_telegram_id(
    db: AsyncSession, telegram_user_id: int
) -> Optional[str]:
    result = await db.execute(
        select(models.User.name)
        .join(
            models.TelegramLink,
            models.TelegramLink.user_id == models.User.user_id,
        )
        .where(models.TelegramLink.telegram_user_id == telegram_user_id)
    )
    return result.scalar_one_or_none()


async def confirm_link(
    db: AsyncSession,
    code: str,
    telegram_user_id: int,
    username: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
) -> ConfirmResult:
    """Привязывает Telegram-аккаунт по одноразовому коду.

    Код блокируется на время транзакции, поэтому два одновременных
    подтверждения не смогут использовать его дважды.
    """
    result = await db.execute(
        select(models.TelegramLinkCode)
        .where(models.TelegramLinkCode.code == code)
        .with_for_update()
    )
    link_code = result.scalar_one_or_none()
    if link_code is None:
        return ConfirmResult(status=LINK_CODE_NOT_FOUND)
    if link_code.used_at is not None:
        return ConfirmResult(status=LINK_CODE_USED)
    if link_code.expires_at < _utcnow():
        return ConfirmResult(status=LINK_CODE_EXPIRED)

    user = (
        await db.execute(
            select(models.User).where(models.User.user_id == link_code.user_id)
        )
    ).scalar_one_or_none()
    if user is None:
        return ConfirmResult(status=LINK_CODE_NOT_FOUND)

    existing_by_tg = await get_link_by_telegram_id(db, telegram_user_id)
    if existing_by_tg is not None and existing_by_tg.user_id != user.user_id:
        return ConfirmResult(status=LINK_TELEGRAM_BUSY)

    existing_by_user = (
        await db.execute(
            select(models.TelegramLink).where(
                models.TelegramLink.user_id == user.user_id
            )
        )
    ).scalar_one_or_none()
    if (
        existing_by_user is not None
        and existing_by_user.telegram_user_id != telegram_user_id
    ):
        return ConfirmResult(status=LINK_USER_BUSY)

    now = _utcnow()
    if existing_by_user is None:
        db.add(
            models.TelegramLink(
                telegram_user_id=telegram_user_id,
                user_id=user.user_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
                linked_at=now,
                last_seen_at=now,
            )
        )
    else:
        existing_by_user.username = username
        existing_by_user.first_name = first_name
        existing_by_user.last_name = last_name
        existing_by_user.last_seen_at = now

    link_code.used_at = now
    await db.flush()
    return ConfirmResult(status=LINK_OK, user_name=user.name)


async def unlink_by_user(db: AsyncSession, user_name: str) -> bool:
    user_id = await users.aget_user_id(db, user_name)
    if user_id is None:
        return False
    result = await db.execute(
        delete(models.TelegramLink).where(
            models.TelegramLink.user_id == user_id
        )
    )
    return bool(result.rowcount)


async def unlink_by_telegram_id(
    db: AsyncSession, telegram_user_id: int
) -> bool:
    result = await db.execute(
        delete(models.TelegramLink).where(
            models.TelegramLink.telegram_user_id == telegram_user_id
        )
    )
    return bool(result.rowcount)


async def touch_last_seen(db: AsyncSession, telegram_user_id: int) -> None:
    link = await get_link_by_telegram_id(db, telegram_user_id)
    if link is not None:
        link.last_seen_at = _utcnow()
        await db.flush()
