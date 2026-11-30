"""Перевод предложений через DeepSeek (OpenAI-совместимый API).

Основной режим — перевести весь абзац одним запросом и получить массив
переводов той же длины (контекст улучшает качество). Если модель вернула
массив другой длины или пустые строки, включается fallback: предложения
переводятся по одному.
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Sequence

import httpx

from settings import Settings

log = logging.getLogger(__name__)

settings = Settings()

# Один и тот же системный промпт на каждом запросе — DeepSeek кэширует
# префикс и берёт за него цену cache hit.
_SYSTEM_PROMPT = (
    "You are a professional literary translator. "
    "Translate every sentence from English to Russian. "
    "Keep the same order and the same number of sentences. "
    "Translate faithfully but naturally, as a published book would read. "
    "Do not add explanations, notes, transliteration or alternatives. "
    'Reply with strict JSON only: {"translations": ["...", "..."]} '
    "where the array length equals the number of input sentences."
)

_MAX_PARALLEL_SENTENCES = 4


class TranslationError(RuntimeError):
    """Перевод недоступен (нет ключа, сеть, ошибка API)."""


@dataclass
class TokenUsage:
    """Расход токенов одного или нескольких LLM-запросов."""

    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.reasoning_tokens + other.reasoning_tokens,
        )


@dataclass
class TranslationResult:
    translations: list[str]
    provider: str
    model: str
    usage: TokenUsage = field(default_factory=TokenUsage)


@dataclass
class ExplanationResult:
    text: str
    provider: str
    model: str
    usage: TokenUsage = field(default_factory=TokenUsage)


_EXPLAIN_SYSTEM_PROMPT = (
    "You are an experienced English teacher and literary translator. "
    "You explain English sentences to a Russian-speaking learner. "
    "Reply in Russian, concisely (up to about 1200 characters), "
    "as plain text with short headings and bullet lines. "
    "Do not use Markdown, tables or code fences."
)


_PHRASE_SYSTEM_PROMPT = (
    "You are a concise English-Russian dictionary for language learners. "
    "Translate each short English phrase or word naturally and briefly "
    "(usually 1-3 words). Keep the original order. Don't add notes, "
    "transcription or alternatives. "
    'Reply with strict JSON only: {"translations": ["...", "..."]} '
    "where the array length equals the number of input phrases."
)


def _output_token_budget(chars: int) -> int:
    """Лимит на ответ.

    deepseek-flash — reasoning-модель: кроме перевода модель тратит токены
    на рассуждение, поэтому бюджет заметно больше длины самого перевода.
    """
    budget = int(chars * 1.2) + 2048
    return max(1024, min(budget, 60_000))


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if not text.startswith("```"):
        return text
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    return re.sub(r"\s*```$", "", text).strip()


def _extract_translations(payload: str, expected: int) -> list[str] | None:
    try:
        data = json.loads(_strip_code_fence(payload))
    except (ValueError, TypeError):
        return None

    items = data.get("translations") if isinstance(data, dict) else data
    if not isinstance(items, list) or len(items) != expected:
        return None
    if not all(isinstance(item, str) and item.strip() for item in items):
        return None
    return [item.strip() for item in items]


async def _chat(
    client: httpx.AsyncClient,
    messages: list[dict],
    max_tokens: int,
    *,
    json_mode: bool = True,
) -> tuple[str, TokenUsage]:
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": max_tokens,
        # Меньше рассуждений — дешевле и быстрее; качество перевода
        # от уровня усилия почти не страдает.
        "reasoning_effort": "low",
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    response = await client.post(
        f"{settings.DEEPSEEK_BASE_URL.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
    )
    if response.status_code >= 400:
        raise TranslationError(
            f"DeepSeek HTTP {response.status_code}: {response.text[:300]}"
        )
    data = response.json()
    usage_data = data.get("usage") or {}
    details = usage_data.get("completion_tokens_details") or {}
    usage = TokenUsage(
        input_tokens=int(usage_data.get("prompt_tokens") or 0),
        output_tokens=int(usage_data.get("completion_tokens") or 0),
        reasoning_tokens=int(details.get("reasoning_tokens") or 0),
    )
    try:
        return data["choices"][0]["message"]["content"], usage
    except (KeyError, IndexError, TypeError) as exc:
        raise TranslationError(f"Unexpected DeepSeek response: {data}") from exc


async def _translate_as_paragraph(
    client: httpx.AsyncClient, sentences: Sequence[str]
) -> tuple[list[str] | None, TokenUsage]:
    chars = sum(len(sentence) for sentence in sentences)
    payload = json.dumps({"sentences": list(sentences)}, ensure_ascii=False)
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Translate the sentences below. "
                f"Return exactly {len(sentences)} translations.\n\n{payload}"
            ),
        },
    ]
    raw, usage = await _chat(client, messages, _output_token_budget(chars))
    return _extract_translations(raw, len(sentences)), usage


async def _translate_single(
    client: httpx.AsyncClient, sentence: str
) -> tuple[str, TokenUsage]:
    payload = json.dumps({"sentences": [sentence]}, ensure_ascii=False)
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Translate the sentence below. "
                "Return exactly 1 translation.\n\n" + payload
            ),
        },
    ]
    raw, usage = await _chat(client, messages, _output_token_budget(len(sentence)))
    parsed = _extract_translations(raw, 1)
    if not parsed:
        raise TranslationError("Model returned no translation")
    return parsed[0], usage


async def _translate_opus(
    texts: Sequence[str], *, target_lang: str
) -> TranslationResult:
    """Перевод через локальный OPUS-MT (CTranslate2) сервис."""
    url = (settings.OPUS_MT_URL or "").strip()
    if not url:
        raise TranslationError("OPUS_MT_URL is not set")
    payload = {"texts": list(texts), "target": target_lang}
    try:
        async with httpx.AsyncClient(
            timeout=settings.TRANSLATION_TIMEOUT_SECONDS
        ) as client:
            response = await client.post(
                f"{url.rstrip('/')}/translate", json=payload
            )
    except httpx.HTTPError as exc:
        raise TranslationError(f"OPUS request failed: {exc}") from exc

    if response.status_code >= 400:
        raise TranslationError(
            f"OPUS HTTP {response.status_code}: {response.text[:300]}"
        )
    data = response.json()
    translations = data.get("translations") or []
    if len(translations) != len(texts) or not all(
        isinstance(item, str) and item.strip() for item in translations
    ):
        raise TranslationError("OPUS returned unexpected translations")
    return TranslationResult(
        [item.strip() for item in translations], "opus", "opus-mt-en-ru"
    )


async def translate_phrases(
    phrases: Sequence[str],
    *,
    target_lang: str | None = None,
    backend: str = "deepseek",
) -> TranslationResult:
    """Переводит смысловые группы одного предложения (для таблицы)."""
    lang = target_lang or settings.TRANSLATION_TARGET_LANG
    if lang != "ru":
        raise TranslationError(f"Unsupported target language: {lang}")

    cleaned = [phrase.strip() for phrase in phrases]
    if not cleaned:
        return TranslationResult([], "deepseek", settings.DEEPSEEK_MODEL)
    if backend == "opus":
        return await _translate_opus(cleaned, target_lang=lang)
    if not settings.DEEPSEEK_API_KEY:
        raise TranslationError("DEEPSEEK_API_KEY is not set")

    payload = json.dumps({"phrases": cleaned}, ensure_ascii=False)
    messages = [
        {"role": "system", "content": _PHRASE_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Translate the phrases below. "
                f"Return exactly {len(cleaned)} translations.\n\n{payload}"
            ),
        },
    ]
    chars = sum(len(phrase) for phrase in cleaned)
    async with httpx.AsyncClient(
        timeout=settings.TRANSLATION_TIMEOUT_SECONDS
    ) as client:
        raw, usage = await _chat(client, messages, _output_token_budget(chars))

    parsed = _extract_translations(raw, len(cleaned))
    if parsed is None:
        raise TranslationError("Model returned unexpected phrase translations")
    return TranslationResult(parsed, "deepseek", settings.DEEPSEEK_MODEL, usage)


async def translate_sentences(
    sentences: Sequence[str],
    *,
    target_lang: str | None = None,
    backend: str = "deepseek",
) -> TranslationResult:
    """Переводит предложения абзаца, сохраняя порядок и количество.

    :raises TranslationError: если перевод невозможен вообще.
    """
    lang = target_lang or settings.TRANSLATION_TARGET_LANG
    if lang != "ru":
        raise TranslationError(f"Unsupported target language: {lang}")

    cleaned = [sentence.strip() for sentence in sentences]
    if not cleaned:
        return TranslationResult([], "deepseek", settings.DEEPSEEK_MODEL)
    if backend == "opus":
        return await _translate_opus(cleaned, target_lang=lang)
    if not settings.DEEPSEEK_API_KEY:
        raise TranslationError("DEEPSEEK_API_KEY is not set")

    model = settings.DEEPSEEK_MODEL
    async with httpx.AsyncClient(
        timeout=settings.TRANSLATION_TIMEOUT_SECONDS
    ) as client:
        if len(cleaned) == 1:
            text, usage = await _translate_single(client, cleaned[0])
            return TranslationResult([text], "deepseek", model, usage)

        paragraph, usage = await _translate_as_paragraph(client, cleaned)
        if paragraph is not None:
            return TranslationResult(paragraph, "deepseek", model, usage)

        # Fallback: количество/содержимое не совпало — переводим по одному.
        log.warning(
            "DeepSeek returned %s translations for %s sentences; "
            "falling back to per-sentence translation",
            "unexpected",
            len(cleaned),
        )
        semaphore = asyncio.Semaphore(_MAX_PARALLEL_SENTENCES)

        async def translate_one(sentence: str) -> tuple[str, TokenUsage]:
            async with semaphore:
                return await _translate_single(client, sentence)

        results = await asyncio.gather(
            *(translate_one(sentence) for sentence in cleaned)
        )
        texts = [text for text, _ in results]
        total = usage
        for _, part_usage in results:
            total = total + part_usage
        return TranslationResult(texts, "deepseek", model, total)


async def explain_sentence(sentence: str, book_name: str) -> ExplanationResult:
    """LLM-разбор предложения: идиомы, отсылки, структура.

    :raises TranslationError: если разбор невозможен.
    """
    text = (sentence or "").strip()
    if not text:
        raise TranslationError("Sentence is empty")
    if not settings.DEEPSEEK_API_KEY:
        raise TranslationError("DEEPSEEK_API_KEY is not set")

    messages = [
        {"role": "system", "content": _EXPLAIN_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f'Book: "{book_name}"\n'
                f'Sentence: "{text}"\n\n'
                "Explain this sentence for a Russian-speaking learner. "
                "Cover all of the following:\n"
                "1) idioms, set expressions and phrasal verbs, if any;\n"
                "2) cultural, literary and language references;\n"
                "3) grammatical structure: clauses, tense/aspect/voice, "
                "what refers to what;\n"
                "4) nonstandard, archaic or unusual constructions.\n"
                "If a point is absent, say briefly that it is absent."
            ),
        },
    ]

    async with httpx.AsyncClient(
        timeout=settings.TRANSLATION_TIMEOUT_SECONDS
    ) as client:
        raw, usage = await _chat(client, messages, 8000, json_mode=False)

    explanation = (raw or "").strip()
    if not explanation:
        raise TranslationError("Model returned no explanation")
    return ExplanationResult(
        explanation, "deepseek", settings.DEEPSEEK_MODEL, usage
    )
