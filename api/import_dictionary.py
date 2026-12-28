"""Импорт словаря linguaai-dict (SQLite) в PostgreSQL.

Пример запуска (внутри API-контейнера):

    python import_dictionary.py /tmp/dict.sqlite \\
        --slug en-2026.11.09-1 \\
        --label "English–Russian (LinguaAI 2026.11.09-1)"

Повторный импорт с тем же slug заменяет существующий словарь.
"""

import argparse
import sqlite3
import sys
import tempfile
from pathlib import Path

import psycopg2
from psycopg2.extras import Json

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from settings import Settings  # noqa: E402


def _csv_line(values) -> str:
    parts: list[str] = []
    for value in values:
        if value is None:
            parts.append("\\N")
        else:
            text = str(value).replace('"', '""')
            parts.append(f'"{text}"')
    return ",".join(parts) + "\n"


def _copy_table(
    pg_cursor,
    sqlite_conn: sqlite3.Connection,
    copy_sql: str,
    select_sql: str,
    transform,
    batch_size: int = 5000,
) -> int:
    total = 0
    with tempfile.TemporaryFile("w+", encoding="utf-8", newline="") as tmp:
        source_cursor = sqlite_conn.execute(select_sql)
        while True:
            rows = source_cursor.fetchmany(batch_size)
            if not rows:
                break
            for row in rows:
                tmp.write(_csv_line(transform(row)))
            total += len(rows)
        tmp.seek(0)
        pg_cursor.copy_expert(copy_sql, tmp)
    return total


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite_path", help="Путь к SQLite-файлу словаря")
    parser.add_argument("--slug", default=None, help="Уникальная метка словаря")
    parser.add_argument("--label", default=None, help="Отображаемое название")
    parser.add_argument("--source", default=None, help="Источник словаря")
    args = parser.parse_args()

    sqlite_path = Path(args.sqlite_path)
    if not sqlite_path.is_file():
        print(f"SQLite file not found: {sqlite_path}", file=sys.stderr)
        return 1

    sqlite_conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    meta = dict(sqlite_conn.execute("SELECT key, value FROM meta").fetchall())
    language = meta.get("language")
    target_language = meta.get("target")
    version = meta.get("version")
    slug = args.slug or f"{language or 'unknown'}-{version or 'v1'}"
    label = (
        args.label
        or f"{language or '?'} → {target_language or '?'} ({version or slug})"
    )

    settings = Settings()
    pg_conn = psycopg2.connect(
        host=settings.DATABASE_HOST,
        port=settings.DATABASE_PORT,
        user=settings.DATABASE_USER,
        password=settings.DATABASE_PASSWORD,
        dbname=settings.DATABASE_NAME,
    )
    pg_conn.autocommit = False

    try:
        with pg_conn.cursor() as cur:
            cur.execute("DELETE FROM dictionaries WHERE slug = %s", (slug,))
            cur.execute(
                """
                INSERT INTO dictionaries (
                    slug, label, language, target_language, version,
                    format, format_version, source, entry_count, meta
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    slug,
                    label,
                    language,
                    target_language,
                    version,
                    meta.get("format"),
                    meta.get("format_version"),
                    args.source,
                    int(meta.get("entries") or 0),
                    Json(
                        {
                            **meta,
                            "source_file": sqlite_path.name,
                        }
                    ),
                ),
            )
            dictionary_id = cur.fetchone()[0]

            entries = _copy_table(
                cur,
                sqlite_conn,
                """
                COPY dictionary_entries (
                    dictionary_id, id, lemma, lemma_key, pos, freq_rank,
                    ipa, ipa_uk, ipa_us, sound_note, example,
                    example_translation, primary_sense, translation_source,
                    enriched
                ) FROM STDIN WITH (FORMAT csv, NULL '\\N')
                """,
                """
                SELECT id, lemma, lemma_key, pos, freq_rank, ipa, ipa_uk,
                       ipa_us, sound_note, example, example_translation,
                       primary_sense, translation_source, enriched
                FROM entry ORDER BY id
                """,
                lambda row: (dictionary_id, *row),
            )

            senses = _copy_table(
                cur,
                sqlite_conn,
                """
                COPY dictionary_senses (
                    dictionary_id, entry_id, ord, translation, translation_key
                ) FROM STDIN WITH (FORMAT csv, NULL '\\N')
                """,
                """
                SELECT entry_id, ord, translation, translation_key
                FROM sense ORDER BY entry_id, ord
                """,
                lambda row: (dictionary_id, *row),
            )

            forms = _copy_table(
                cur,
                sqlite_conn,
                """
                COPY dictionary_forms (
                    dictionary_id, form_key, entry_id, form, tags
                ) FROM STDIN WITH (FORMAT csv, NULL '\\N')
                """,
                """
                SELECT form_key, entry_id, form, tags
                FROM form ORDER BY form_key, entry_id, form
                """,
                lambda row: (dictionary_id, *row),
            )

            cur.execute(
                "UPDATE dictionaries SET entry_count = %s WHERE id = %s",
                (entries, dictionary_id),
            )
        pg_conn.commit()
    except Exception:
        pg_conn.rollback()
        raise
    finally:
        pg_conn.close()
        sqlite_conn.close()

    print(
        f"Imported dictionary '{label}' (slug={slug}): "
        f"{entries} entries, {senses} senses, {forms} forms"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
