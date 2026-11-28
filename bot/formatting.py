"""Формирование rich-сообщений бота.

Чтение идёт по предложениям: каждое предложение — rich-сообщение, внутри
которого английский текст (с разбором структуры), скрытый перевод, слова на
изучении и кнопки. Разбор приходит позже и добавляется через edit.

Вывод разбора зависит от пользовательской настройки ``display``:

- ``off`` — без разбора;
- ``colors`` — в браузере настоящие цвета, в Telegram — эмодзи-метки;
- ``emoji`` — цветные метки перед фрагментами;
- ``labels`` — надстрочные сокращения ролей;
- ``tree`` — дерево зависимостей в ``<pre>``;
- ``table`` — таблица «роль → текст».
"""

import html
from typing import Any, Optional

ROLE_INLINE_MODES = {"emoji", "colors", "labels"}


def _escape(text: str) -> str:
    return html.escape(text, quote=False)


def _format_int(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def build_header(
    book_name: str,
    paragraph: int,
    min_paragraph: Optional[int] = None,
    max_paragraph: Optional[int] = None,
) -> str:
    """Заголовок абзаца — отдельное (классическое) сообщение."""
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
                f"Абзац {_format_int(index)} из {_format_int(total)} · "
                f"{percent}%"
            )
            return "\n".join(lines)
    lines.append(f"Абзац {_format_int(paragraph)}")
    return "\n".join(lines)


def _highlight_escaped(escaped: str, words: list[str]) -> str:
    """Жирный для слов на изучении в уже экранированном тексте."""
    import re

    patterns = sorted({_escape(w) for w in words if w}, key=len, reverse=True)
    if not patterns:
        return escaped
    regex = re.compile(
        r"(?<![\w'-])(" + "|".join(map(re.escape, patterns)) + r")(?![\w'-])",
        re.IGNORECASE,
    )
    return regex.sub(lambda m: f"<b>{m.group(0)}</b>", escaped)


def _study_word_texts(sentence: dict[str, Any]) -> list[str]:
    return [
        word.get("word") or ""
        for word in (sentence.get("study_words") or [])
    ]


def _render_inline(
    text: str, groups: list[dict[str, Any]], display: str, words: list[str]
) -> str:
    parts: list[str] = []
    position = 0
    for group in groups:
        start = int(group.get("start") or 0)
        end = int(group.get("end") or 0)
        role = group.get("role")
        if start < position or end <= start or not role:
            continue
        if start > position:
            parts.append(
                _highlight_escaped(_escape(text[position:start]), words)
            )
        chunk = _highlight_escaped(_escape(text[start:end]), words)
        if display in ("emoji", "colors"):
            parts.append(f"{group.get('emoji') or ''} {chunk}")
        else:  # labels
            short = _escape(group.get("short") or "")
            parts.append(f"{chunk}<sup>{short}</sup>")
        position = end
    if position < len(text):
        parts.append(_highlight_escaped(_escape(text[position:]), words))
    return "".join(parts)


def _plain_sentence(text: str, words: list[str]) -> str:
    return _highlight_escaped(_escape(text), words)


def _legend_block(structure: dict[str, Any]) -> str:
    legend = structure.get("legend") or []
    if not legend:
        return ""
    items = [
        f"{_escape(item.get('emoji') or '')} {_escape(item.get('label') or '')}"
        for item in legend
    ]
    return f"<p>{' · '.join(items)}</p>"


def _tree_block(structure: dict[str, Any]) -> str:
    tree = (structure.get("tree") or "").strip()
    if not tree:
        return ""
    return f"<pre>{_escape(tree)}</pre>"


def _table_block(structure: dict[str, Any]) -> str:
    groups = structure.get("groups") or []
    if not groups:
        return ""
    rows = [
        "<tr><th>Роль</th><th>Текст</th></tr>",
    ]
    for group in groups:
        rows.append(
            "<tr>"
            f"<td>{_escape(group.get('label') or '')}</td>"
            f"<td>{_escape(group.get('text') or '')}</td>"
            "</tr>"
        )
    return "<table>" + "".join(rows) + "</table>"


def _translation_block(translation: Optional[str]) -> str:
    text = (translation or "").strip()
    if not text:
        return ""
    return f"<p><tg-spoiler>{_escape(text)}</tg-spoiler></p>"


def _words_block(sentence: dict[str, Any]) -> str:
    study_words = sentence.get("study_words") or []
    if not study_words:
        return ""
    items: list[str] = []
    for word in study_words:
        name = _escape(word.get("word") or "")
        transcription = word.get("transcription")
        translation = (word.get("translations") or "").strip()
        translation = translation.splitlines()[0].strip() if translation else ""
        if len(translation) > 120:
            translation = translation[:119].rstrip() + "…"
        line = f"<b>{name}</b>"
        if transcription:
            line += f" [{_escape(transcription)}]"
        if translation:
            line += f" — {_escape(translation)}"
        items.append(f"<li>{line}</li>")
    return (
        "<p><b>Слова на изучении:</b></p><ul>"
        + "".join(items)
        + "</ul>"
    )


def build_sentence_html(
    sentence: dict[str, Any],
    translation: Optional[str],
    structure: Optional[dict[str, Any]],
    display: Optional[str],
) -> str:
    """Rich HTML одного предложения."""
    text = sentence.get("text") or ""
    words = _study_word_texts(sentence)
    mode = display or "off"
    groups = (structure or {}).get("groups") or []

    if structure and mode in ROLE_INLINE_MODES and groups:
        sentence_html = _render_inline(text, groups, mode, words)
    else:
        sentence_html = _plain_sentence(text, words)

    blocks = [f"<p>{sentence_html}</p>"]
    blocks.append(_translation_block(translation))
    blocks.append(_words_block(sentence))

    if structure and mode in ("emoji", "colors"):
        blocks.append(_legend_block(structure))
    elif structure and mode == "tree":
        blocks.append(_tree_block(structure))
    elif structure and mode == "table":
        blocks.append(_table_block(structure))

    return "".join(block for block in blocks if block)


def build_explanation_html(explanation: str) -> str:
    text = _escape((explanation or "").strip())
    if not text:
        return "<p>Разбор пустой.</p>"
    return (
        "<p><b>Разбор предложения</b></p>"
        f"<blockquote expandable>{text}</blockquote>"
    )
