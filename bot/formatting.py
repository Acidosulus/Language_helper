"""Формирование rich-сообщений бота.

Чтение идёт по предложениям: каждое предложение — rich-сообщение, внутри
которого английский текст (с разбором структуры), скрытый перевод, слова на
изучении и кнопки. Разбор приходит позже и добавляется через edit.

Вывод разбора зависит от пользовательской настройки ``display``:

- ``off`` — без разбора;
- ``colors`` — в браузере настоящие цвета, в Telegram — эмодзи-метки;
- ``emoji`` — цветные метки перед фрагментами;
- ``labels`` — надстрочные сокращения ролей;
- ``marks`` — акценты без цвета (mark/underline/italic/их комбинации);
- ``qtree`` — упрощённое дерево с вопросами (перед ним — сам текст);
- ``tree`` — полное дерево зависимостей в ``<pre>``;
- ``table`` — таблица «роль → текст»;
- ``table_full`` — таблица «слово/роль/вопрос/перевод» (LLM-перевод фраз).

Независимо от режима можно включить «Смысловые группы» (``chunks=True``) —
они встраиваются в то же предложение квадратными скобками, вместе с
разметкой ролей (эмодзи/цвет/акценты/подписи).
"""

import html
from typing import Any, Optional

ROLE_INLINE_MODES = {"emoji", "colors", "labels", "marks"}

# Какую разметку получает роль в режиме ``marks``. Несколько тегов
# через ``+`` — вложенные акценты, различимых комбинаций хватает на 5 ролей.
DEFAULT_ACCENTS = {
    "subject": "mark",
    "predicate": "u",
    "object": "mark+u",
    "adverbial": "i",
    "clause": "mark+i",
}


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
        word.get("word") or "" for word in (sentence.get("study_words") or [])
    ]


def _accent_tags(accent: Optional[str]) -> list[str]:
    return [tag for tag in (accent or "").split("+") if tag]


def _wrap_accent(text: str, accent: Optional[str]) -> str:
    """Оборачивает фрагмент в акцентные теги (``mark``, ``u``, ``i``…)."""
    tags = _accent_tags(accent)
    if not tags:
        return text
    opened = "".join(f"<{tag}>" for tag in tags)
    closed = "".join(f"</{tag}>" for tag in reversed(tags))
    return f"{opened}{text}{closed}"


def _role_accent(group: dict[str, Any]) -> Optional[str]:
    """Акцент роли: из API, иначе локальный запасной вариант."""
    return group.get("accent") or DEFAULT_ACCENTS.get(group.get("role") or "")


def _render_segments(
    text: str,
    groups: list[dict[str, Any]],
    display: Optional[str],
    words: list[str],
    chunk_spans: Optional[list[dict[str, Any]]] = None,
) -> str:
    """Рисует предложение по интервалам, совмещая роли и смысловые группы.

    Границы групп ролей и смысловых групп (``chunk_spans``) собираются в
    единую сетку: каждый интервал получает разметку роли (если режим её
    рисует) и квадратные скобки, если входит в смысловую группу. Так
    получается **одно** предложение, а не дубль.
    """
    spans = sorted(
        (int(span.get("start") or 0), int(span.get("end") or 0))
        for span in (chunk_spans or [])
        if int(span.get("end") or 0) > int(span.get("start") or 0)
    )
    length = len(text)
    boundaries = {0, length}
    for group in groups:
        for value in (group.get("start"), group.get("end")):
            try:
                point = int(value)
            except (TypeError, ValueError):
                continue
            if 0 <= point <= length:
                boundaries.add(point)
    for start, end in spans:
        boundaries.add(max(0, min(length, start)))
        boundaries.add(max(0, min(length, end)))
    points = sorted(boundaries)

    chunk_starts = {start for start, _ in spans}
    chunk_ends = {end for _, end in spans}
    decorate = display in ROLE_INLINE_MODES

    parts: list[str] = []
    for left, right in zip(points, points[1:]):
        if right <= left:
            continue
        group = None
        if decorate:
            for candidate in groups:
                start = int(candidate.get("start") or 0)
                end = int(candidate.get("end") or 0)
                if start <= left < end:
                    group = candidate
                    break
        piece = _highlight_escaped(_escape(text[left:right]), words)
        if group is not None and group.get("role"):
            start = int(group.get("start") or 0)
            end = int(group.get("end") or 0)
            if display == "colors":
                color = _escape(group.get("color") or "inherit")
                piece = f'<span style="color:{color}">{piece}</span>'
            elif display == "emoji":
                if left == start:
                    piece = f"{group.get('emoji') or ''} {piece}"
            elif display == "marks":
                piece = _wrap_accent(piece, _role_accent(group))
            else:  # labels
                if right == end:
                    piece = f"{piece}<sup>{_escape(group.get('short') or '')}</sup>"
        if left in chunk_starts:
            piece = "[" + piece
        if right in chunk_ends:
            piece = piece + "]"
        parts.append(piece)
    return "".join(parts)


def _plain_sentence(text: str, words: list[str]) -> str:
    return _highlight_escaped(_escape(text), words)


def _legend_block(structure: dict[str, Any], mode: str = "emoji") -> str:
    legend = structure.get("legend") or []
    if not legend:
        return ""
    items = []
    for item in legend:
        label = _escape(item.get("label") or "")
        if mode == "marks":
            items.append(_wrap_accent(label, _role_accent(item)))
        else:
            items.append(f"{_escape(item.get('emoji') or '')} {label}")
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


def _phrase_tree_block(structure: dict[str, Any]) -> str:
    tree = (structure.get("phrase_tree") or "").strip()
    if not tree:
        return ""
    return f"<pre>{_escape(tree)}</pre>"


def _phrase_table_block(structure: dict[str, Any]) -> str:
    phrases = structure.get("phrases") or []
    if not phrases:
        return ""
    rows = [
        "<tr><th>Слово</th><th>Роль</th><th>Вопрос</th><th>Перевод</th></tr>",
    ]
    for item in phrases:
        rows.append(
            "<tr>"
            f"<td>{_escape(item.get('text') or '')}</td>"
            f"<td>{_escape(item.get('role_label') or '')}</td>"
            f"<td>{_escape(item.get('question') or '')}</td>"
            f"<td>{_escape(item.get('translation') or '')}</td>"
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
    return "<p><b>Слова на изучении:</b></p><ul>" + "".join(items) + "</ul>"


def build_sentence_html(
    sentence: dict[str, Any],
    translation: Optional[str],
    structure: Optional[dict[str, Any]],
    display: Optional[str],
    chunks: bool = False,
    analysis: Optional[str] = None,
) -> str:
    """Rich HTML одного предложения.

    ``display`` рисует само предложение (off/colors/emoji/labels/marks),
    ``analysis`` добавляет дополнительное пояснение под переводом
    (off/qtree/tree/table/table_full).
    """
    text = sentence.get("text") or ""
    words = _study_word_texts(sentence)
    mode = display or "off"
    analysis_mode = analysis or "off"
    groups = (structure or {}).get("groups") or []
    chunk_spans = (
        (structure or {}).get("chunk_spans") if chunks and structure else None
    )

    # Скобки смысловых групп встраиваются в то же предложение, а не выводятся
    # отдельной строкой.
    if structure and mode in ROLE_INLINE_MODES and groups:
        sentence_html = _render_segments(text, groups, mode, words, chunk_spans)
    elif chunk_spans:
        sentence_html = _render_segments(text, [], None, words, chunk_spans)
    else:
        sentence_html = _plain_sentence(text, words)
    blocks = [f"<p>{sentence_html}</p>"]

    blocks.append(_translation_block(translation))

    # Дополнительное пояснение — сразу под переводом.
    if structure:
        blocks.append(_analysis_block(structure, analysis_mode))

    blocks.append(_words_block(sentence))

    if structure and mode == "colors":
        # Легенда остаётся только для настоящих цветов (виджет).
        blocks.append(_legend_block(structure, mode))

    return "".join(block for block in blocks if block)


def _analysis_block(structure: dict[str, Any], mode: str) -> str:
    """Дополнительное пояснение под переводом (дерево/таблица)."""
    if mode == "qtree":
        return _phrase_tree_block(structure)
    if mode == "tree":
        return _tree_block(structure)
    if mode == "table":
        return _table_block(structure)
    if mode == "table_full":
        return _phrase_table_block(structure)
    return ""


def build_sentence_plain(
    sentence: dict[str, Any], translation: Optional[str]
) -> str:
    """Простой HTML-безопасный текст предложения для запасного пути.

    Используется, когда Telegram отклонил rich-сообщение: пользователь должен
    увидеть текст, а не пустоту. Теги допустимы только из обычного HTML
    parse_mode (``b``, ``i``).
    """
    text = _plain_sentence(
        sentence.get("text") or "", _study_word_texts(sentence)
    )
    parts = [text]

    translation_text = (translation or "").strip()
    if translation_text:
        parts.append(f"<i>{_escape(translation_text)}</i>")

    study_words = sentence.get("study_words") or []
    if study_words:
        lines: list[str] = []
        for word in study_words:
            name = _escape(word.get("word") or "")
            translated = (word.get("translations") or "").strip()
            translated = (
                translated.splitlines()[0].strip() if translated else ""
            )
            if len(translated) > 120:
                translated = translated[:119].rstrip() + "…"
            line = f"<b>{name}</b>"
            if translated:
                line += f" — {_escape(translated)}"
            lines.append(line)
        parts.append("<b>Слова на изучении:</b> " + "; ".join(lines))

    return "\n\n".join(part for part in parts if part)


def build_explanation_html(explanation: str) -> str:
    text = _escape((explanation or "").strip())
    if not text:
        return "<p>Разбор пустой.</p>"
    return (
        "<p><b>Разбор предложения</b></p>"
        f"<blockquote expandable>{text}</blockquote>"
    )


def build_explanation_plain(explanation: str) -> str:
    """Тот же разбор, но без rich-разметки (запасной путь)."""
    text = _escape((explanation or "").strip())
    if not text:
        return "Разбор пустой."
    return f"<b>Разбор предложения</b>\n\n{text}"


def build_sentence_widget(
    sentence: dict[str, Any],
    translation: Optional[str],
    structure: Optional[dict[str, Any]],
    chunks: bool = False,
) -> tuple[str, int]:
    """HTML для Telegram-виджета: настоящие цвета слов.

    Виджет нельзя редактировать, поэтому вызывается только когда все данные
    (перевод и разбор) уже готовы. Возвращает HTML и рекомендуемую высоту.
    """
    text = sentence.get("text") or ""
    words = _study_word_texts(sentence)
    groups = (structure or {}).get("groups") or []
    chunk_spans = (
        (structure or {}).get("chunk_spans") if chunks and structure else None
    )

    sentence_html = _render_segments(
        text, groups, "colors", words, chunk_spans
    )
    if not sentence_html:
        sentence_html = _highlight_escaped(_escape(text), words)

    html_parts = [
        '<div style="font-size:16px;line-height:1.65">',
        sentence_html,
        "</div>",
    ]

    translation_text = (translation or "").strip()
    if translation_text:
        html_parts.append(
            '<div style="margin-top:10px;font-size:14px">'
            '<details><summary style="cursor:pointer;opacity:.75">'
            "Перевод</summary>"
            f'<div style="margin-top:4px">{_escape(translation_text)}</div>'
            "</details></div>"
        )

    study_words = sentence.get("study_words") or []
    if study_words:
        lines: list[str] = []
        for word in study_words:
            name = _escape(word.get("word") or "")
            transcription = word.get("transcription")
            translated = (word.get("translations") or "").strip()
            translated = (
                translated.splitlines()[0].strip() if translated else ""
            )
            if len(translated) > 100:
                translated = translated[:99].rstrip() + "…"
            line = f"<b>{name}</b>"
            if transcription:
                line += f" [{_escape(transcription)}]"
            if translated:
                line += f" — {_escape(translated)}"
            lines.append(f"<div>• {line}</div>")
        html_parts.append(
            '<div style="margin-top:9px;font-size:13px;opacity:.9">'
            "<b>Слова на изучении:</b>" + "".join(lines) + "</div>"
        )

    legend = (structure or {}).get("legend") or []
    if legend:
        items = []
        for item in legend:
            color = _escape(item.get("color") or "inherit")
            label = _escape(item.get("label") or "")
            items.append(f'<span style="color:{color}">●</span> {label}')
        html_parts.append(
            '<div style="margin-top:7px;font-size:12px;opacity:.75">'
            + " &nbsp; ".join(items)
            + "</div>"
        )

    html_text = "".join(html_parts)

    # Грубая оценка высоты: строки предложения + перевод + слова + легенда.
    line_count = max(1, (len(text) // 38) + 1)
    height = 34 + line_count * 26
    if translation_text:
        height += 28
    if study_words:
        height += 24 + 20 * len(study_words)
    if legend:
        height += 22
    return html_text, max(120, min(600, height))
