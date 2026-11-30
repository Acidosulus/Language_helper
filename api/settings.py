from typing import Optional

from pydantic.v1 import BaseSettings


class Settings(BaseSettings):
    DATABASE_HOST: str
    DATABASE_PORT: int
    DATABASE_USER: str
    DATABASE_PASSWORD: str
    DATABASE_NAME: str

    # --- Telegram bot integration ---
    # Token of the bot created in BotFather. Empty means the bot is disabled.
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    # Public bot username without "@", used to build t.me deep links.
    TELEGRAM_BOT_USERNAME: Optional[str] = None
    # Shared secret the bot service uses to call the internal bot API.
    BOT_API_TOKEN: Optional[str] = None
    # How long a link code stays valid, in minutes.
    TELEGRAM_LINK_CODE_TTL_MINUTES: int = 10

    # --- Sentence translation (DeepSeek, OpenAI-compatible API) ---
    DEEPSEEK_API_KEY: Optional[str] = None
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-flash"
    TRANSLATION_TARGET_LANG: str = "ru"
    TRANSLATION_TIMEOUT_SECONDS: float = 120.0
    # Local OPUS-MT (CTranslate2) service, e.g. http://opus-mt:8000.
    OPUS_MT_URL: Optional[str] = None

    # --- Sentence structure (spaCy) ---
    # Comma-separated spaCy models installed in the image; the first is default.
    STRUCTURE_MODELS: str = "en_core_web_sm,en_core_web_md"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"
