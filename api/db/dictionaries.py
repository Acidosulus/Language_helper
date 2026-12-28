"""Работа с импортированными словарями и поиск словарных статей."""

import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db import dto, models


def normalize_word(raw: str) -> str:
    """Нормализует слово из текста для поиска по словарю."""
    value = (raw or "").strip()
    value = value.replace("’", "'").replace("‘", "'").replace("`", "'")
    value = re.sub(r"^[^\w'-]+|[^\w'-]+$", "", value)
    value = value.strip("'-")
    return value.lower()


def dictionary_to_out(dictionary: models.Dictionary) -> dto.DictionaryOut:
    return dto.DictionaryOut.model_validate(dictionary)


async def list_dictionaries(db: AsyncSession) -> list[models.Dictionary]:
    result = await db.execute(
        select(models.Dictionary).order_by(models.Dictionary.id)
    )
    return list(result.scalars().all())


def resolve_dictionary(
    stored_slug: Optional[str],
    dictionaries: list[models.Dictionary],
) -> Optional[models.Dictionary]:
    """Выбирает словарь: NULL -> первый доступный, "" -> выключен."""
    if not dictionaries:
        return None
    if stored_slug is None:
        return dictionaries[0]
    if stored_slug == "":
        return None
    for dictionary in dictionaries:
        if dictionary.slug == stored_slug:
            return dictionary
    return dictionaries[0]


async def _entries_by_lemma(
    db: AsyncSession, dictionary_id: int, lemma_key: str
) -> list[models.DictionaryEntry]:
    result = await db.execute(
        select(models.DictionaryEntry)
        .where(models.DictionaryEntry.dictionary_id == dictionary_id)
        .where(models.DictionaryEntry.lemma_key == lemma_key)
        .order_by(
            models.DictionaryEntry.primary_sense.desc(),
            models.DictionaryEntry.freq_rank.asc().nullslast(),
            models.DictionaryEntry.entry_id.asc(),
        )
    )
    return list(result.scalars().all())


async def _entries_by_ids(
    db: AsyncSession, dictionary_id: int, entry_ids: list[int]
) -> list[models.DictionaryEntry]:
    if not entry_ids:
        return []
    result = await db.execute(
        select(models.DictionaryEntry)
        .where(models.DictionaryEntry.dictionary_id == dictionary_id)
        .where(models.DictionaryEntry.entry_id.in_(entry_ids))
        .order_by(
            models.DictionaryEntry.primary_sense.desc(),
            models.DictionaryEntry.freq_rank.asc().nullslast(),
            models.DictionaryEntry.entry_id.asc(),
        )
    )
    return list(result.scalars().all())


def lookup_to_syllable(
    lookup: dto.DictionaryLookupOut,
    fallback_word: str = "",
) -> dto.Syllable:
    """Собирает слово на запоминание из найденной словарной статьи."""
    entries = lookup.entries
    if not entries:
        return dto.Syllable(
            word=fallback_word or lookup.word,
            paragraphs=[],
        )

    primary = entries[0]
    word = primary.lemma or lookup.normalized or fallback_word
    transcription = next(
        (
            entry.ipa or entry.ipa_uk or entry.ipa_us
            for entry in entries
            if entry.ipa or entry.ipa_uk or entry.ipa_us
        ),
        None,
    )

    translations: list[str] = []
    seen_translations: set[str] = set()
    for entry in entries:
        for sense in entry.senses:
            text = (sense.translation or "").strip()
            if text and text not in seen_translations:
                seen_translations.add(text)
                translations.append(text)

    paragraphs: list[dto.SyllableParagraph] = []
    seen_examples: set[str] = set()
    for entry in entries:
        example = (entry.example or "").strip()
        if not example or example in seen_examples:
            continue
        seen_examples.add(example)
        paragraphs.append(
            dto.SyllableParagraph(
                example=example,
                translate=(entry.example_translation or "").strip(),
                sequence=len(paragraphs) + 1,
            )
        )

    examples_text = "\n".join(
        f"{item.example} — {item.translate}".strip(" —")
        for item in paragraphs
    )

    return dto.Syllable(
        syllable_id=None,
        word=word,
        transcription=transcription,
        translations="\n".join(translations),
        examples=examples_text or None,
        show_count=0,
        ready=0,
        last_view=None,
        user_id=None,
        paragraphs=paragraphs,
    )


async def lookup_word(
    db: AsyncSession,
    dictionary: models.Dictionary,
    word: str,
) -> dto.DictionaryLookupOut:
    """Ищет статью по слову (по лемме, а затем по словоформам)."""
    normalized = normalize_word(word)
    dictionary_out = dictionary_to_out(dictionary)
    if not normalized:
        return dto.DictionaryLookupOut(
            dictionary=dictionary_out, word=word, normalized=""
        )

    entries = await _entries_by_lemma(db, dictionary.id, normalized)
    source = "lemma"
    matched_forms: list[dto.DictionaryFormOut] = []

    if not entries and normalized.endswith("'s"):
        alternate = normalized[:-2].strip("'-")
        if alternate:
            entries = await _entries_by_lemma(db, dictionary.id, alternate)
            if entries:
                normalized = alternate

    if not entries:
        form_result = await db.execute(
            select(models.DictionaryForm)
            .where(models.DictionaryForm.dictionary_id == dictionary.id)
            .where(models.DictionaryForm.form_key == normalized)
            .order_by(models.DictionaryForm.entry_id)
        )
        forms = list(form_result.scalars().all())
        if forms:
            entry_ids = list({form.entry_id for form in forms})
            entries = await _entries_by_ids(db, dictionary.id, entry_ids)
            seen_forms: set[tuple[str, str]] = set()
            for form in forms:
                key = (form.form, form.tags)
                if key in seen_forms:
                    continue
                seen_forms.add(key)
                matched_forms.append(
                    dto.DictionaryFormOut(form=form.form, tags=form.tags)
                )
            source = "form" if entries else "none"
        else:
            source = "none"

    if not entries:
        return dto.DictionaryLookupOut(
            dictionary=dictionary_out,
            word=word,
            normalized=normalized,
            source="none",
        )

    entry_ids = [entry.entry_id for entry in entries]
    senses_result = await db.execute(
        select(models.DictionarySense)
        .where(models.DictionarySense.dictionary_id == dictionary.id)
        .where(models.DictionarySense.entry_id.in_(entry_ids))
        .order_by(
            models.DictionarySense.entry_id,
            models.DictionarySense.ord,
        )
    )
    senses_by_entry: dict[int, list[dto.DictionarySenseOut]] = {}
    for sense in senses_result.scalars().all():
        senses_by_entry.setdefault(sense.entry_id, []).append(
            dto.DictionarySenseOut(ord=sense.ord, translation=sense.translation)
        )

    return dto.DictionaryLookupOut(
        dictionary=dictionary_out,
        word=word,
        normalized=normalized,
        source=source,
        matched_forms=matched_forms,
        entries=[
            dto.DictionaryEntryOut(
                id=entry.entry_id,
                lemma=entry.lemma,
                pos=entry.pos,
                freq_rank=entry.freq_rank,
                ipa=entry.ipa,
                ipa_uk=entry.ipa_uk,
                ipa_us=entry.ipa_us,
                sound_note=entry.sound_note,
                example=entry.example,
                example_translation=entry.example_translation,
                primary_sense=entry.primary_sense,
                translation_source=entry.translation_source,
                enriched=entry.enriched,
                senses=senses_by_entry.get(entry.entry_id, []),
            )
            for entry in entries
        ],
    )
