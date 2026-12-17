"""Перевод предложений через DeepSeek (OpenAI-совместимый API).

Основной режим — перевести весь абзац одним запросом и получить массив
переводов той же длины (контекст улучшает качество). Если модель вернула
массив другой длины или пустые строки, включается fallback: предложения
переводятся по одному.
"""

import asyncio
import json
import logging
import random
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
    temperature: float = 0.2,
) -> tuple[str, TokenUsage]:
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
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


# --- Тренировка по морфологии русского языка ---

MORPHEME_TYPES = (
    "prefix",
    "root",
    "suffix",
    "ending",
    "postfix",
    "connecting_vowel",
)

_MORPHEME_TYPE_ALIASES = {
    "prefix": "prefix",
    "приставка": "prefix",
    "root": "root",
    "корень": "root",
    "suffix": "suffix",
    "суффикс": "suffix",
    "ending": "ending",
    "окончание": "ending",
    "postfix": "postfix",
    "постфикс": "postfix",
    "connecting_vowel": "connecting_vowel",
    "соединительная_гласная": "connecting_vowel",
    "соединительная гласная": "connecting_vowel",
    "интерфикс": "connecting_vowel",
    "interfix": "connecting_vowel",
}

_MORPHOLOGY_WORD_SYSTEM_PROMPT = (
    "You are a Russian language teacher preparing morphology exercises. "
    "Pick one real standard Russian dictionary word familiar to school "
    "students (never invent words or use rare/obsolete forms) with a rich "
    "morphemic structure. No hyphens, spaces, abbreviations or proper "
    "names. Follow the user's constraints but always choose a natural, "
    "existing word. "
    'Reply with strict JSON only: {"word": "..."}'
)

_MORPHOLOGY_WORD_THEMES = (
    "природа и погода",
    "школа и учёба",
    "труд и профессии",
    "дом и быт",
    "транспорт и дороги",
    "искусство и музыка",
    "спорт и движение",
    "путешествия",
    "времена года",
    "дружба и общение",
    "техника и изобретения",
    "город и улица",
)

_MORPHOLOGY_WORD_STRUCTURES = (
    "приставка + корень + суффикс + окончание",
    "приставка + приставка + корень + суффикс + окончание",
    "корень + суффикс + суффикс + окончание",
    "приставка + корень + суффикс + суффикс + окончание",
    "два корня с соединительной гласной + суффикс + окончание",
    "корень + суффикс + окончание",
)

_MORPHOLOGY_WORD_POS = ("имя существительное", "имя прилагательное", "глагол")

_MORPHOLOGY_CHECK_SYSTEM_PROMPT = (
    "You are a strict but fair Russian language teacher. "
    "You check a learner's morphemic parsing of a Russian word and grade it. "
    "Allowed morpheme type ids (use only these): "
    "prefix, root, suffix, ending, postfix, connecting_vowel. "
    "Russian labels: приставка, корень, суффикс, окончание, постфикс, "
    "соединительная гласная. "
    "The correct morphemes must cover the whole word exactly in order, "
    "without gaps or overlaps, and every morpheme must have the right type. "
    "Grade scale: 5 = fully correct, 4 = minor mistakes, "
    "3 = significant but partial, 2 = mostly wrong, 1 = wrong or empty. "
    "percent is an honest estimate from 0 to 100. "
    "feedback is a short explanation in Russian (1-3 sentences). "
    "Reply with strict JSON only: "
    '{"correct_morphemes": [{"text": "...", "type": "root"}], '
    '"percent": 0, "grade": 1, "feedback": "..."}'
)


def _extract_json_object(payload: str) -> dict | None:
    try:
        data = json.loads(_strip_code_fence(payload))
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _normalize_morpheme_type(value) -> str | None:
    if not isinstance(value, str):
        return None
    key = value.strip().lower().replace("-", "_")
    return _MORPHEME_TYPE_ALIASES.get(key)


def _compact_letters(text: str) -> str:
    return re.sub(r"\s+", "", text.lower().replace("ё", "е"))


def _extract_morphology_word(payload: str) -> str | None:
    data = _extract_json_object(payload)
    if not data:
        return None
    word = data.get("word")
    if not isinstance(word, str):
        return None
    word = word.strip().lower().strip("«»\"'.,!? ")
    if not re.fullmatch(r"[а-яё]+", word) or len(word) < 6:
        return None
    return word


def _extract_morphology_check(payload: str, word: str) -> dict | None:
    data = _extract_json_object(payload)
    if data is None:
        return None
    raw_items = data.get("correct_morphemes")
    if not isinstance(raw_items, list) or not raw_items:
        return None
    morphemes: list[dict] = []
    for item in raw_items:
        if not isinstance(item, dict):
            return None
        text = item.get("text")
        if not isinstance(text, str) or not text.strip():
            return None
        mtype = _normalize_morpheme_type(item.get("type"))
        if mtype is None:
            return None
        morphemes.append({"text": text.strip().lower(), "type": mtype})
    joined = _compact_letters("".join(m["text"] for m in morphemes))
    if joined != _compact_letters(word):
        return None
    try:
        percent = int(round(float(data.get("percent"))))
        grade = int(round(float(data.get("grade"))))
    except (TypeError, ValueError):
        return None
    feedback = data.get("feedback")
    return {
        "morphemes": morphemes,
        "percent": max(0, min(100, percent)),
        "grade": max(1, min(5, grade)),
        "feedback": feedback.strip() if isinstance(feedback, str) else "",
    }


@dataclass
class MorphologyWordResult:
    word: str
    provider: str
    model: str
    usage: TokenUsage = field(default_factory=TokenUsage)


@dataclass
class MorphologyCheckResult:
    morphemes: list[dict]
    percent: int
    grade: int
    feedback: str
    provider: str
    model: str
    usage: TokenUsage = field(default_factory=TokenUsage)


def _morphology_word_prompt(exclude: Sequence[str]) -> str:
    pos = random.choice(_MORPHOLOGY_WORD_POS)
    theme = random.choice(_MORPHOLOGY_WORD_THEMES)
    structure = random.choice(_MORPHOLOGY_WORD_STRUCTURES)
    length = random.randint(9, 15)
    excluded = ", ".join(exclude) if exclude else "none"
    return (
        "Give one new Russian exercise word that satisfies these preferences:\n"
        f"- part of speech: {pos}\n"
        f"- length about {length} letters\n"
        f"- morphemic structure: {structure}\n"
        f"- topic or meaning: {theme}\n"
        f"- do NOT use any of these words: {excluded}\n"
        "The word must be a real, natural, commonly known Russian word.\n"
        'Reply with strict JSON only: {"word": "..."}'
    )


async def generate_morphology_word(
    exclude: Sequence[str] | None = None,
) -> MorphologyWordResult:
    """Придумывает одно сложное по морфемному составу русское слово."""
    if not settings.DEEPSEEK_API_KEY:
        raise TranslationError("DEEPSEEK_API_KEY is not set")
    excluded: list[str] = []
    for item in exclude or ():
        word = (item or "").strip().lower()
        if word and word not in excluded:
            excluded.append(word)
    total = TokenUsage()
    async with httpx.AsyncClient(
        timeout=settings.TRANSLATION_TIMEOUT_SECONDS
    ) as client:
        for _ in range(4):
            messages = [
                {"role": "system", "content": _MORPHOLOGY_WORD_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": _morphology_word_prompt(excluded),
                },
            ]
            raw, usage = await _chat(
                client, messages, 2000, temperature=1.0
            )
            total = total + usage
            word = _extract_morphology_word(raw)
            if word and word not in excluded:
                return MorphologyWordResult(
                    word, "deepseek", settings.DEEPSEEK_MODEL, total
                )
            if word:
                excluded.append(word)
    raise TranslationError("Model returned no valid Russian word")


async def check_morphology(
    word: str, morphemes: Sequence[dict]
) -> MorphologyCheckResult:
    """Проверяет разбор слова по морфемам и выставляет процент и оценку."""
    cleaned_word = (word or "").strip().lower()
    if not cleaned_word:
        raise TranslationError("Word is empty")
    if not settings.DEEPSEEK_API_KEY:
        raise TranslationError("DEEPSEEK_API_KEY is not set")
    normalized = []
    for item in morphemes:
        text = str(item.get("text") or "").strip().lower()
        mtype = _normalize_morpheme_type(item.get("type"))
        if text and mtype:
            normalized.append({"text": text, "type": mtype})
    messages = [
        {"role": "system", "content": _MORPHOLOGY_CHECK_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f'Word: "{cleaned_word}"\n'
                "Learner's answer (morphemes left to right): "
                f"{json.dumps(normalized, ensure_ascii=False)}\n\n"
                "Check the parsing and reply with strict JSON."
            ),
        },
    ]
    total = TokenUsage()
    async with httpx.AsyncClient(
        timeout=settings.TRANSLATION_TIMEOUT_SECONDS
    ) as client:
        for _ in range(2):
            raw, usage = await _chat(client, messages, 4000)
            total = total + usage
            parsed = _extract_morphology_check(raw, cleaned_word)
            if parsed:
                return MorphologyCheckResult(
                    morphemes=parsed["morphemes"],
                    percent=parsed["percent"],
                    grade=parsed["grade"],
                    feedback=parsed["feedback"],
                    provider="deepseek",
                    model=settings.DEEPSEEK_MODEL,
                    usage=total,
                )
    raise TranslationError("Model returned invalid morphology check")
