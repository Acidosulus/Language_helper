import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection, URL
from sqlalchemy.ext.asyncio import create_async_engine

# Make the application package importable regardless of the current directory.
BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from db import models  # noqa: E402
from settings import Settings  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

_settings = Settings()
DATABASE_URL = URL.create(
    "postgresql+asyncpg",
    username=_settings.DATABASE_USER,
    password=_settings.DATABASE_PASSWORD,
    host=_settings.DATABASE_HOST,
    port=_settings.DATABASE_PORT,
    database=_settings.DATABASE_NAME,
)

# Source of truth for the schema: the SQLAlchemy models.
target_metadata = models.Base.metadata

# Objects that exist in the legacy database but are not part of the application
# models. Autogenerate ignores them, so a routine migration never drops them;
# removing them is a separate, deliberate decision.
LEGACY_TABLES = frozenset(
    {
        "words",
        "messages",
        "hp_transitions",
        "hp_tile_click_log",
        "user_syllable_log",
    }
)

LEGACY_COLUMNS = frozenset({("users", "password_hash")})


def include_object(object_, name, type_, reflected, compare_to):
    if type_ == "table" and name in LEGACY_TABLES:
        return False
    if type_ == "column" and (object_.table.name, name) in LEGACY_COLUMNS:
        return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=DATABASE_URL.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = create_async_engine(DATABASE_URL, poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
