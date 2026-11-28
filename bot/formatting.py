"""Формирование сообщений бота: заголовок, предложения, перевод.

Чтение идёт по предложениям: каждое предложение — отдельное сообщение,
внутри которого английский текст, скрытый перевод и слова на изучении.
Заголовок абзаца отправляется отдельным первым сообщением.

Telegram скрывает текст под ``<tg-spoiler>`` (parse_mode=HTML) и учитывает
его в лимите сообщения, поэтому перевод при необходимости подрезается.
"""

import html
import re
from typing import Any, Iterable, Optional

MAX_MESSAGE_LENGTH = 3800


def _escape(text: str) -> str:
    return html.escape(text, quote=False)


def _highlight(text: str, words: Iterable[str]) -> str:
    """Выделяет слова на изучении жирным в уже экранированном тексте."""
    patterns = sorted({_escape(w) for w in words if w}, key=len, reverse=True)
    if not patterns:
        return text
    regex = re.compile(
        r"(?<![\w'-])(" + "|".join(map(re.escape, patterns)) + r")(?![\w'-])",
        re.IGNORECASE,
    )
    return regex.sub(lambda m: f"<b>{m.group(0)}</b>", text)


def _format_int(value: int) -> str:
    """12345 -> '12 345' (неразрывные пробелы не нужны, обычный норм)."""
    return f"{value:,}".replace(",", " ")


def build_header(
    book_name: str,
    paragraph: int,
    min_paragraph: Optional[int] = None,
    max_paragraph: Optional[int] = None,
) -> str:
    """Заголовок абзаца — отдельное сообщение перед предложениями.

    Показывает позицию внутри книги: ``Абзац 4 778 из 8 547 · 56%``.
    """
    lines = [f"<b>{_escape(book_name)}</b>"]
    if (
        min_paragraph is not None
        and max_paragraph is not None
        and max_paragraph >= min_paragraph
    ):
        total = max_paragraph - min_paragraph + 1
        index = paragraph - min_paragraph + 1
        if 1 <= index <= total:
            percent = max(1, round(index * 100 / total))
            lines.append(
                f"Абзац {_format_int(index)} из {_format_int(total)} "
                f"· {percent}%"
            )
            return "\n".join(lines)

    lines.append(f"Абзац {_format_int(paragraph)}")
    return "\n".join(lines)


def _words_block(study_words: list[dict[str, Any]]) -> str:
    if not study_words:
        return ""
    lines = ["<b>Слова на изучении:</b>"]
    for word in study_words:
        name = _escape(word.get("word") or "")
        transcription = word.get("transcription")
        # В БД перевод слова — многострочный словарный текст; в сообщение
        # берём первую строку и ограничиваем длину.
        translation = (word.get("translations") or "").strip()
        translation = translation.splitlines()[0].strip() if translation else ""
        if len(translation) > 120:
            translation = translation[:119].rstrip() + "…"
        line = f"• <b>{name}</b>"
        if transcription:
            line += f" [{_escape(transcription)}]"
        if translation:
            line += f" — {_escape(translation)}"
        lines.append(line)
    return "\n".join(lines)


def _translation_block(translation: str, budget: int) -> str:
    """Скрытый перевод; режется под оставшийся лимит сообщения."""
    if not translation:
        return ""
    escaped = _escape(translation.strip())
    prefix = "<tg-spoiler>"
    suffix = "</tg-spoiler>"
    room = budget - len(prefix) - len(suffix)
    if room < 40:
        return ""
    if len(escaped) > room:
        escaped = escaped[: room - 1].rstrip() + "…"
    return f"{prefix}{escaped}{suffix}"


def build_sentence_message(
    sentence: dict[str, Any], translation: Optional[str] = None
) -> str:
    """HTML-сообщение одного предложения.

    ``sentence`` — элемент ответа API: ``text`` и ``study_words``.
    """
    study_words = sentence.get("study_words") or []
    words = [word.get("word") for word in study_words]
    body = _highlight(_escape(sentence.get("text") or ""), words)

    blocks = [body]
    used = len(body)

    if translation:
        # Резервируем место под слова, чтобы они не потерялись из-за перевода.
        reserve = min(600, len(_words_block(study_words)))
        if len(words) == 0:
            reserve = 0
        block = _translation_block(
            translation, MAX_MESSAGE_LENGTH - used - reserve - 2
        )
        if block:
            blocks.append(block)
            used += len(block) + 2

    words_block = _words_block(study_words)
    if words_block and used + len(words_block) + 2 <= MAX_MESSAGE_LENGTH:
        blocks.append(words_block)

    return "\n\n".join(blocks)

