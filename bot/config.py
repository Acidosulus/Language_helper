"""Настройки сервиса бота, читаются из переменных окружения."""

import os
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Config:
    bot_token: str
    api_base_url: str
    bot_api_token: str
    telegram_proxy: Optional[str] = None


_ALLOWED_PROXY_SCHEMES = {"http", "https", "socks4", "socks5"}


def _load_proxy() -> Optional[str]:
    """Читает TELEGRAM_PROXY и проверяет, что это корректный URL прокси."""
    proxy = (os.getenv("TELEGRAM_PROXY") or "").strip()
    if not proxy:
        return None

    parts = urlsplit(proxy)
    if (
        parts.scheme not in _ALLOWED_PROXY_SCHEMES
        or not parts.hostname
        or not parts.port
    ):
        raise RuntimeError(
            "TELEGRAM_PROXY must look like "
            "http://user:password@host:port "
            f"(got scheme={parts.scheme!r})"
        )
    return proxy


def mask_proxy(proxy: str) -> str:
    """Скрывает логин/пароль прокси, чтобы не светить их в логах."""
    parts = urlsplit(proxy)
    host = parts.hostname or ""
    netloc = f"{host}:{parts.port}" if parts.port else host
    return f"{parts.scheme}://{netloc}"


def load_config() -> Config:
    bot_token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    if not bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")

    bot_api_token = (os.getenv("BOT_API_TOKEN") or "").strip()
    if not bot_api_token:
        raise RuntimeError("BOT_API_TOKEN is not set")

    api_base_url = (os.getenv("API_BASE_URL") or "http://api:8000").strip()

    return Config(
        bot_token=bot_token,
        api_base_url=api_base_url.rstrip("/"),
        bot_api_token=bot_api_token,
        telegram_proxy=_load_proxy(),
    )
