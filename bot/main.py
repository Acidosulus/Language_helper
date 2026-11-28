"""Точка входа сервиса Telegram-бота (long polling)."""

import asyncio
import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.types import TelegramObject

from api_client import ApiClient
from config import load_config, mask_proxy
from handlers import router, set_widgets_enabled

log = logging.getLogger(__name__)


class ApiClientMiddleware(BaseMiddleware):
    """Прокидывает ApiClient в аргументы обработчиков."""

    def __init__(self, api: ApiClient):
        self._api = api

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        data["api"] = self._api
        return await handler(event, data)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    config = load_config()
    set_widgets_enabled(config.widgets_enabled)
    api = ApiClient(config.api_base_url, config.bot_api_token)

    # Прокси нужен там, где api.telegram.org недоступен напрямую (например, PROD).
    # aiohttp-socks умеет и HTTP, и SOCKS; без TELEGRAM_PROXY поведение прежнее.
    session = (
        AiohttpSession(proxy=config.telegram_proxy)
        if config.telegram_proxy
        else None
    )
    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        session=session,
    )
    dispatcher = Dispatcher()
    dispatcher.message.middleware(ApiClientMiddleware(api))
    dispatcher.callback_query.middleware(ApiClientMiddleware(api))
    dispatcher.include_router(router)

    log.info("Starting bot, API at %s", config.api_base_url)
    if config.widgets_enabled:
        log.info("HTML widgets are enabled (TELEGRAM_WIDGETS)")
    else:
        log.info(
            "HTML widgets are disabled; 'colors' mode falls back to emoji "
            "markers (set TELEGRAM_WIDGETS=1 to enable)"
        )
    if config.telegram_proxy:
        log.info(
            "Telegram traffic goes through proxy %s",
            mask_proxy(config.telegram_proxy),
        )
    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
