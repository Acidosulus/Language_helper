"""Кэш переводов и озвучки предложений.

Перевод хранится построчно (ключ — предложение + язык), потому что бот
показывает предложения отдельными сообщениями. Генерация при этом идёт
по абзацу: так модель видит контекст и выдаёт согласованный перевод.
"""

import hashlib
from typing import Iterable, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db import models


def text_hash(text: str) -> str:
    """Хэш исходного текста: защищает кэш от устаревших переводов."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def phrase_hash(phrase: str) -> str:
    """Ключ кэша перевода смысловой группы."""
    return hashlib.sha256(phrase.encode("utf-8")).hexdigest()


async def get_cached_translations(
    db: AsyncSession,
    sentences: Sequence[models.Sentence],
    lang: str,
) -> dict[int, str]:
    """Возвращает переводы только для актуальных версий предложений."""
    ids = [sentence.id_sentence for sentence in sentences]
    if not ids:
        return {}

    result = await db.execute(
        select(models.SentenceTranslation).where(
            models.SentenceTranslation.sentence_id.in_(ids),
            models.SentenceTranslation.lang == lang,
        )
    )
    cached = {row.sentence_id: row for row in result.scalars().all()}

    translations: dict[int, str] = {}
    for sentence in sentences:
        row = cached.get(sentence.id_sentence)
        if row is not None and row.source_hash == text_hash(sentence.sentence):
            translations[sentence.id_sentence] = row.text
    return translations


async def save_translations(
    db: AsyncSession,
    sentences: Sequence[models.Sentence],
    translations: Iterable[str],
    *,
    lang: str,
    provider: Optional[str],
    model: Optional[str],
) -> dict[int, str]:
    """Сохраняет переводы (upsert) и возвращает карту sentence_id -> перевод."""
    saved: dict[int, str] = {}
    for sentence, translation in zip(sentences, translations):
        text = (translation or "").strip()
        if not text:
            continue
        saved[sentence.id_sentence] = text
        stmt = insert(models.SentenceTranslation).values(
            sentence_id=sentence.id_sentence,
            lang=lang,
            source_hash=text_hash(sentence.sentence),
            text=text,
            provider=provider,
            model=model,
        )
        await db.execute(
            stmt.on_conflict_do_update(
                index_elements=["sentence_id", "lang"],
                set_={
                    "source_hash": stmt.excluded.source_hash,
                    "text": stmt.excluded.text,
                    "provider": stmt.excluded.provider,
                    "model": stmt.excluded.model,
                },
            )
        )
    return saved


async def get_cached_explanation(
    db: AsyncSession, sentence_id: int, lang: str, source_hash: str
) -> Optional[str]:
    result = await db.execute(
        select(models.SentenceExplanation).where(
            models.SentenceExplanation.sentence_id == sentence_id,
            models.SentenceExplanation.lang == lang,
        )
    )
    row = result.scalar_one_or_none()
    if row is None or row.source_hash != source_hash:
        return None
    return row.text


async def save_explanation(
    db: AsyncSession,
    sentence_id: int,
    *,
    lang: str,
    source_hash: str,
    text: str,
    provider: Optional[str],
    model: Optional[str],
) -> None:
    stmt = insert(models.SentenceExplanation).values(
        sentence_id=sentence_id,
        lang=lang,
        source_hash=source_hash,
        text=text,
        provider=provider,
        model=model,
    )
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["sentence_id", "lang"],
            set_={
                "source_hash": stmt.excluded.source_hash,
                "text": stmt.excluded.text,
                "provider": stmt.excluded.provider,
                "model": stmt.excluded.model,
            },
        )
    )


async def get_cached_phrase_translations(
    db: AsyncSession,
    sentence_id: int,
    lang: str,
    source_hash: str,
    phrases: Sequence[str],
) -> dict[str, str]:
    """Переводы смысловых групп, актуальные для текущей версии предложения."""
    hashes = {phrase_hash(phrase): phrase for phrase in phrases if phrase}
    if not hashes:
        return {}

    result = await db.execute(
        select(models.PhraseTranslation).where(
            models.PhraseTranslation.sentence_id == sentence_id,
            models.PhraseTranslation.lang == lang,
            models.PhraseTranslation.phrase_hash.in_(list(hashes)),
        )
    )
    translations: dict[str, str] = {}
    for row in result.scalars().all():
        if row.source_hash != source_hash:
            continue
        translations[row.phrase] = row.text
    return translations


async def save_phrase_translations(
    db: AsyncSession,
    sentence_id: int,
    *,
    lang: str,
    source_hash: str,
    translations: dict[str, str],
    provider: Optional[str],
    model: Optional[str],
) -> None:
    for phrase, text in translations.items():
        phrase = (phrase or "").strip()
        text = (text or "").strip()
        if not phrase or not text:
            continue
        stmt = insert(models.PhraseTranslation).values(
            sentence_id=sentence_id,
            lang=lang,
            phrase_hash=phrase_hash(phrase),
            phrase=phrase,
            source_hash=source_hash,
            text=text,
            provider=provider,
            model=model,
        )
        await db.execute(
            stmt.on_conflict_do_update(
                index_elements=["sentence_id", "lang", "phrase_hash"],
                set_={
                    "phrase": stmt.excluded.phrase,
                    "source_hash": stmt.excluded.source_hash,
                    "text": stmt.excluded.text,
                    "provider": stmt.excluded.provider,
                    "model": stmt.excluded.model,
                },
            )
        )


async def get_cached_audio(
    db: AsyncSession, sentence_id: int, lang: str, source_hash: str
) -> Optional[models.SentenceAudio]:
    result = await db.execute(
        select(models.SentenceAudio).where(
            models.SentenceAudio.sentence_id == sentence_id,
            models.SentenceAudio.lang == lang,
        )
    )
    row = result.scalar_one_or_none()
    if row is None or row.source_hash != source_hash:
        return None
    return row


async def save_audio(
    db: AsyncSession,
    sentence_id: int,
    *,
    lang: str,
    source_hash: str,
    content: bytes,
    content_type: str,
) -> None:
    stmt = insert(models.SentenceAudio).values(
        sentence_id=sentence_id,
        lang=lang,
        source_hash=source_hash,
        content_type=content_type,
        content=content,
    )
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["sentence_id", "lang"],
            set_={
                "source_hash": stmt.excluded.source_hash,
                "content_type": stmt.excluded.content_type,
                "content": stmt.excluded.content,
            },
        )
    )
