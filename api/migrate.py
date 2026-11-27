"""Apply database migrations, adopting pre-existing databases.

Behaviour:
  * empty database                     -> ``alembic upgrade head`` (creates schema)
  * tables but no ``alembic_version``  -> stamp the base revision, then upgrade
  * ``alembic_version`` present        -> ``alembic upgrade head``

The "stamp the base revision" branch is what lets us adopt the databases that
were created before Alembic existed (dev/prod seeded from a dump): their schema
is treated as the initial revision, and every later migration is applied on top.

Migrations are guarded by a PostgreSQL advisory lock, so several API containers
starting at the same time cannot apply them concurrently.
"""

import logging
import sys
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL

from settings import Settings

BASE_DIR = Path(__file__).resolve().parent

# Arbitrary but stable key for pg_advisory_lock.
MIGRATION_LOCK_KEY = 8_142_331_907

CONNECT_ATTEMPTS = 30
CONNECT_DELAY_SECONDS = 2

log = logging.getLogger("migrate")


def _database_url(drivername: str) -> URL:
    settings = Settings()
    return URL.create(
        drivername,
        username=settings.DATABASE_USER,
        password=settings.DATABASE_PASSWORD,
        host=settings.DATABASE_HOST,
        port=settings.DATABASE_PORT,
        database=settings.DATABASE_NAME,
    )


def _alembic_config() -> Config:
    config = Config(str(BASE_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BASE_DIR / "migrations"))
    return config


def _wait_for_database(engine) -> None:
    """Wait until the database accepts connections (container start ordering)."""
    last_error: Exception | None = None
    for attempt in range(1, CONNECT_ATTEMPTS + 1):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001 - any driver error means "not ready"
            last_error = exc
            log.warning(
                "Database is not ready yet (attempt %d/%d): %s",
                attempt,
                CONNECT_ATTEMPTS,
                exc,
            )
            time.sleep(CONNECT_DELAY_SECONDS)
    raise RuntimeError("Database did not become available") from last_error


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    config = _alembic_config()
    engine = create_engine(_database_url("postgresql+psycopg2"))

    try:
        _wait_for_database(engine)

        with engine.connect() as connection:
            connection.execute(
                text("SELECT pg_advisory_lock(:key)"),
                {"key": MIGRATION_LOCK_KEY},
            )
            try:
                tables = set(inspect(connection).get_table_names())
                has_version_table = "alembic_version" in tables
                existing_tables = tables - {"alembic_version"}

                if not has_version_table and existing_tables:
                    base_revision = ScriptDirectory.from_config(
                        config
                    ).get_base()
                    if base_revision is None:
                        log.error(
                            "No migration revisions found; "
                            "cannot baseline the database."
                        )
                        return 1
                    log.warning(
                        "Database has %d tables but no alembic_version; "
                        "stamping base revision %s as the baseline.",
                        len(existing_tables),
                        base_revision,
                    )
                    command.stamp(config, base_revision)

                command.upgrade(config, "head")
            finally:
                connection.execute(
                    text("SELECT pg_advisory_unlock(:key)"),
                    {"key": MIGRATION_LOCK_KEY},
                )
    finally:
        engine.dispose()

    log.info("Database schema is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
