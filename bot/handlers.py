"""Обработчики команд и кнопок бота.

Чтение устроено так: заголовок абзаца — отдельное сообщение, затем по одному
сообщению на предложение (английский текст, скрытый перевод, слова на
изучении, кнопка озвучки), в конце — сообщение с навигацией по абзацам.

Перевод приходит лениво: если в кэше его нет, сообщения уходят сразу, а
фоновой задачей API догружает перевод, после чего сообщения обновляются
через edit.
"""

import asyncio
import gzip
import logging
import re
from dataclasses import dataclass, field
from html import escape as html_escape
from io import BytesIO
from typing import Any, Optional

from aiogram import F, Router
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InputRichMessage,
    Message,
    ReplyParameters,
)

from api_client import ApiClient, ApiError
from formatting import (
    build_explanation_html,
    build_explanation_plain,
    build_header,
    build_sentence_html,
    build_sentence_plain,
    build_sentence_widget,
)
from keyboards import (
    back_to_books_keyboard,
    books_keyboard,
    delete_confirm_keyboard,
    reading_keyboard,
    sentence_keyboard,
)

log = logging.getLogger(__name__)

router = Router(name="language-helper")

# Одноразовый код привязки (secrets.token_urlsafe(8) — ровно 11 символов).
_LINK_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

_BOOK_EXTENSIONS = (".txt", ".fb2", ".epub")
_BOOK_IMPORT_LIMIT = 20 * 1024 * 1024

LINK_ERRORS = {
    "code_not_found": "Код не найден. Сгенерируйте новый код на сайте.",
    "code_expired": "Код истёк. Сгенерируйте новый код на сайте.",
    "code_used": "Этот код уже использован. Сгенерируйте новый.",
    "telegram_busy": (
        "Этот Telegram уже привязан к другому аккаунту. "
        "Сначала отвяжите его на сайте."
    ),
    "user_busy": (
        "К аккаунту на сайте уже привязан другой Telegram. "
        "Сначала отвяжите его на сайте."
    ),
}


@dataclass
class ParagraphState:
    """Что сейчас показано в чате: сообщения и данные для edit."""

    book_id: int
    paragraph: int
    token: int
    header_id: Optional[int] = None
    nav_id: Optional[int] = None
    # (message_id, sentence_id) в порядке отправки
    messages: list[tuple[int, int]] = field(default_factory=list)
    sentence_data: dict[int, dict[str, Any]] = field(default_factory=dict)
    translations: dict[int, str] = field(default_factory=dict)
    structures: dict[int, dict[str, Any]] = field(default_factory=dict)
    rendered: dict[int, str] = field(default_factory=dict)
    # Предложения, отправленные простым текстом (rich-сообщение отклонено).
    plain: set[int] = field(default_factory=set)
    display: str = "off"
    analysis: str = "off"
    chunks: bool = False
    model: Optional[str] = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


@dataclass
class SentMessage:
    """Результат отправки rich-сообщения с учётом запасного пути."""

    message: Optional[Message] = None
    plain: bool = False


_paragraphs: dict[int, ParagraphState] = {}
_state_tokens: dict[int, int] = {}
_translation_tasks: dict[int, asyncio.Task] = {}
_structure_tasks: dict[int, asyncio.Task] = {}
# Telegram отключил виджеты (INPUT_MEDIA_WIDGET_NOT_ALLOWED) для обычных ботов
# в production — см. tdlib/telegram-bot-api#947. По умолчанию виджеты выключены;
# включить снова можно переменной TELEGRAM_WIDGETS=1, когда Telegram вернёт фичу.
_widgets_allowed = False


def set_widgets_enabled(enabled: bool) -> None:
    """Включает или выключает попытки отправлять HTML-виджеты."""
    global _widgets_allowed
    _widgets_allowed = bool(enabled)


def _effective_display(display: Optional[str]) -> str:
    """Без доступных виджетов режим ``colors`` показываем эмодзи-метками."""
    mode = display or "off"
    if mode == "colors" and not _widgets_allowed:
        return "emoji"
    return mode


def _gzip_size(text: str) -> int:
    return len(gzip.compress(text.encode("utf-8"), 9))


def _not_linked_text() -> str:
    return (
        "Аккаунт не привязан.\n\n"
        "Откройте на сайте «Настройки → Telegram», получите код "
        "и отправьте его сюда командой:\n"
        "<code>/link КОД</code>"
    )


async def _send(
    message: Message,
    text: str,
    *,
    reply_markup: Any = None,
    audio: Optional[BufferedInputFile] = None,
) -> Optional[Message]:
    """Отправка с ретраем на флуд-лимиты Telegram."""
    if audio is not None:
        chat_id = message.chat.id
        try:
            return await message.bot.send_audio(
                chat_id=chat_id,
                audio=audio,
                reply_to_message_id=message.message_id,
            )
        except TelegramRetryAfter as exc:
            log.warning("Telegram flood limit, retry in %s s", exc.retry_after)
            await asyncio.sleep(exc.retry_after)
        except TelegramBadRequest:
            pass
        except TelegramForbiddenError:
            return None
        try:
            return await message.bot.send_audio(chat_id=chat_id, audio=audio)
        except Exception as exc:  # noqa: BLE001
            log.warning("send_audio failed: %s", exc)
            return None

    for _ in range(3):
        try:
            return await message.answer(text, reply_markup=reply_markup)
        except TelegramRetryAfter as exc:
            log.warning("Telegram flood limit, retry in %s s", exc.retry_after)
            await asyncio.sleep(exc.retry_after)
        except TelegramForbiddenError:
            return None
        except TelegramBadRequest as exc:
            log.warning("send failed: %s", exc)
            return None
    return None


async def _delete_messages(
    bot: Any, chat_id: int, message_ids: list[int]
) -> None:
    if not message_ids:
        return
    for start in range(0, len(message_ids), 100):
        chunk = message_ids[start : start + 100]
        try:
            await bot.delete_messages(chat_id=chat_id, message_ids=chunk)
        except Exception as exc:  # noqa: BLE001 - сообщения могли уже исчезнуть
            log.debug("delete_messages failed: %s", exc)


def _drop_book_state(chat_id: int, book_id: int) -> Optional[ParagraphState]:
    """Убирает состояние чтения книги и отменяет его фоновые задачи."""
    state = _paragraphs.get(chat_id)
    if state is None or state.book_id != book_id:
        return None
    _paragraphs.pop(chat_id, None)
    _state_tokens[chat_id] = _state_tokens.get(chat_id, state.token) + 1
    for task in (
        _translation_tasks.pop(chat_id, None),
        _structure_tasks.pop(chat_id, None),
    ):
        if task is not None:
            task.cancel()
    return state


async def _send_books(message: Message, api: ApiClient, tg_id: int) -> None:
    try:
        context = await api.context(tg_id)
    except ApiError as exc:
        log.warning("context failed: %s", exc)
        await message.answer(
            "Не удалось получить список книг. Попробуйте позже."
        )
        return

    if not context.get("linked"):
        await message.answer(_not_linked_text())
        return

    books = context.get("books") or []
    if not books:
        await message.answer(
            f"Привет, {context.get('user_name')}!\n\n"
            "У вас пока нет книг. Добавьте книгу на сайте или пришлите "
            "сюда файл .txt, .fb2 или .epub."
        )
        return

    await message.answer(
        f"Привет, {context.get('user_name')}!\n\nВыберите книгу:",
        reply_markup=books_keyboard(books),
    )


@router.message(CommandStart())
async def handle_start(
    message: Message, command: CommandObject, api: ApiClient
) -> None:
    tg_id = message.from_user.id
    payload = (command.args or "").strip()

    if payload:
        await _confirm_link(message, api, tg_id, payload)
        return

    await _send_books(message, api, tg_id)


@router.message(Command("link"))
async def handle_link(
    message: Message, command: CommandObject, api: ApiClient
) -> None:
    code = (command.args or "").strip()
    if not code:
        await message.answer(
            "Укажите код: <code>/link КОД</code>\n"
            "Код выдаётся на сайте в разделе «Настройки → Telegram»."
        )
        return
    await _confirm_link(message, api, message.from_user.id, code)


async def _confirm_link(
    message: Message, api: ApiClient, tg_id: int, code: str
) -> None:
    user = message.from_user
    try:
        result = await api.confirm_link(
            code=code,
            telegram_user_id=tg_id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )
    except ApiError as exc:
        log.warning("confirm_link failed: %s", exc)
        await message.answer("Не удалось привязать аккаунт. Попробуйте позже.")
        return

    status = result.get("status")
    if status == "ok":
        await message.answer(
            f"Готово! Аккаунт <b>{result.get('user_name')}</b> привязан.\n\n"
            "Теперь можно читать книги прямо здесь.",
        )
        await _send_books(message, api, tg_id)
        return

    await message.answer(
        LINK_ERRORS.get(status, "Не удалось привязать аккаунт.")
    )


@router.message(Command("books"))
async def handle_books(message: Message, api: ApiClient) -> None:
    await _send_books(message, api, message.from_user.id)


@router.message(Command("unlink"))
async def handle_unlink(message: Message, api: ApiClient) -> None:
    try:
        result = await api.unlink(message.from_user.id)
    except ApiError as exc:
        log.warning("unlink failed: %s", exc)
        await message.answer("Не удалось отвязать аккаунт. Попробуйте позже.")
        return

    if result.get("removed"):
        await message.answer(
            "Аккаунт отвязан. Чтобы привязать снова, получите новый код на сайте."
        )
    else:
        await message.answer("Аккаунт и так не был привязан.")


@router.message(Command("help"))
async def handle_help(message: Message) -> None:
    await message.answer(
        "<b>Команды</b>\n"
        "/books — список книг\n"
        "/link КОД — привязать аккаунт\n"
        "/unlink — отвязать аккаунт\n\n"
        "Код для привязки выдаётся на сайте в разделе "
        "«Настройки → Telegram». Его можно отправить как командой "
        "<code>/link КОД</code>, так и просто сообщением с кодом.\n\n"
        "Чтобы добавить книгу, отправьте её файлом .txt, .fb2 или .epub."
    )


@router.callback_query(F.data == "l")
async def handle_books_callback(
    callback: CallbackQuery, api: ApiClient
) -> None:
    await callback.answer()
    if callback.message is not None:
        await _send_books(callback.message, api, callback.from_user.id)


@router.callback_query(F.data.startswith("b:"))
async def handle_open_book(callback: CallbackQuery, api: ApiClient) -> None:
    await callback.answer()
    if callback.message is None:
        return
    _, book_id, paragraph = callback.data.split(":")
    await _show_paragraph(
        callback.message,
        api,
        callback.from_user.id,
        int(book_id),
        int(paragraph),
    )


@router.callback_query(F.data.startswith("d:"))
async def handle_delete_book(callback: CallbackQuery, api: ApiClient) -> None:
    await callback.answer()
    if callback.message is None:
        return
    try:
        book_id = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        return
    await callback.message.answer(
        "Удалить книгу? Это действие необратимо: текст книги, прогресс "
        "чтения и кэши переводов будут удалены.",
        reply_markup=delete_confirm_keyboard(book_id),
    )


@router.callback_query(F.data.startswith("dy:"))
async def handle_delete_book_confirm(
    callback: CallbackQuery, api: ApiClient
) -> None:
    await callback.answer("Удаляю…")
    if callback.message is None:
        return
    try:
        book_id = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        return

    tg_id = callback.from_user.id
    chat_id = callback.message.chat.id
    try:
        await api.delete_book(tg_id, book_id)
    except ApiError as exc:
        log.warning("delete book failed: %s", exc)
        if exc.status_code == 403:
            await callback.message.answer(_not_linked_text())
        elif exc.status_code == 404:
            try:
                await callback.message.edit_text("Книга уже удалена.")
            except TelegramBadRequest:
                pass
        else:
            await callback.message.answer(
                "Не удалось удалить книгу. Попробуйте позже."
            )
        return

    state = _drop_book_state(chat_id, book_id)
    if state is not None:
        old_ids = [msg_id for _, msg_id in state.messages]
        if state.header_id is not None:
            old_ids.append(state.header_id)
        if state.nav_id is not None:
            old_ids.append(state.nav_id)
        await _delete_messages(callback.message.bot, chat_id, old_ids)

    try:
        await callback.message.edit_text("✅ Книга удалена.")
    except TelegramBadRequest:
        pass
    await _send_books(callback.message, api, tg_id)


@router.callback_query(F.data.startswith("n:"))
async def handle_navigate(callback: CallbackQuery, api: ApiClient) -> None:
    await callback.answer()
    if callback.message is None:
        return
    _, book_id, paragraph = callback.data.split(":")
    await _show_paragraph(
        callback.message,
        api,
        callback.from_user.id,
        int(book_id),
        int(paragraph),
    )


@router.callback_query(F.data.startswith("t:"))
async def handle_tts(callback: CallbackQuery, api: ApiClient) -> None:
    parts = callback.data.split(":")
    tg_id = callback.from_user.id

    # Новый формат: t:<sentence_id> — озвучка одного предложения.
    if len(parts) == 2:
        try:
            sentence_id = int(parts[1])
        except ValueError:
            await callback.answer("Не понял кнопку")
            return
        await callback.answer("Готовлю озвучку…")
        if callback.message is None:
            return
        try:
            audio = await api.sentence_audio(tg_id, sentence_id)
        except ApiError as exc:
            log.warning("sentence audio failed: %s", exc)
            await callback.message.answer("Не удалось озвучить предложение.")
            return
        result = await _send(
            callback.message,
            "",
            audio=BufferedInputFile(
                audio, filename=f"sentence_{sentence_id}.mp3"
            ),
        )
        if result is None:
            await callback.message.answer("Не удалось отправить озвучку.")
        return

    # Старый формат t:<book_id>:<paragraph> — совместимость со старыми
    # сообщениями в уже открытых чатах.
    if len(parts) != 3:
        await callback.answer("Не понял кнопку")
        return
    if callback.message is None:
        return
    _, book_id, paragraph = parts
    await callback.answer("Готовлю озвучку…")
    try:
        data = await api.paragraph(tg_id, int(book_id), int(paragraph))
        text = " ".join(
            sentence.get("text") or ""
            for sentence in data.get("sentences") or []
        ).strip()
    except ApiError as exc:
        log.warning("paragraph failed: %s", exc)
        await callback.message.answer("Не удалось загрузить абзац.")
        return

    if not text:
        await callback.message.answer("В этом абзаце нет текста для озвучки.")
        return

    try:
        audio_bytes = await api.tts(text)
    except ApiError as exc:
        log.warning("tts failed: %s", exc)
        await callback.message.answer("Не удалось озвучить текст.")
        return

    await _send(
        callback.message,
        "",
        audio=BufferedInputFile(audio_bytes, filename="paragraph.mp3"),
    )


async def _send_rich(
    message: Message,
    html_text: str,
    *,
    plain_text: Optional[str] = None,
    reply_markup: Any = None,
    reply_parameters: Optional[ReplyParameters] = None,
) -> SentMessage:
    """Отправляет rich-сообщение; при отказе — простой текст.

    ``plain_text`` обязателен для чтения: если Telegram отклонил rich-разметку,
    пользователь всё равно должен получить предложение. Без него возвращается
    пустой результат (и это логируется).
    """
    rich = InputRichMessage(html=html_text)
    for _ in range(3):
        try:
            sent = await message.bot.send_rich_message(
                chat_id=message.chat.id,
                rich_message=rich,
                reply_markup=reply_markup,
                reply_parameters=reply_parameters,
            )
            return SentMessage(sent)
        except TelegramRetryAfter as exc:
            log.warning("Telegram flood limit, retry in %s s", exc.retry_after)
            await asyncio.sleep(exc.retry_after)
        except TelegramForbiddenError:
            return SentMessage()
        except TelegramBadRequest as exc:
            log.warning(
                "send_rich failed: %s | html_len=%s gzip_len=%s fallback=%s",
                exc,
                len(html_text),
                _gzip_size(html_text),
                plain_text is not None,
            )
            if plain_text is None:
                return SentMessage()
            fallback = await _send(
                message, plain_text, reply_markup=reply_markup
            )
            return SentMessage(fallback, plain=fallback is not None)
    return SentMessage()


async def _send_widget(
    message: Message,
    html_text: str,
    *,
    reply_markup: Any = None,
) -> Optional[Message]:
    """Отправляет HTML-виджет (настоящие цвета).

    Telegram ограничивает сжатый HTML 4096 байтами; если не влезает,
    возвращаем None — вызывающий код откатится на rich-сообщение.
    """
    compressed = gzip.compress(html_text.encode("utf-8"), 9)
    if len(compressed) > 4096:
        log.warning("widget is too large after gzip: %s bytes", len(compressed))
        return None
    try:
        return await message.bot.send_widget(
            chat_id=message.chat.id,
            html=html_text,
            reply_markup=reply_markup,
        )
    except TelegramRetryAfter as exc:
        await asyncio.sleep(exc.retry_after)
    except TelegramForbiddenError:
        return None
    except TelegramBadRequest as exc:
        message_text = str(exc)
        if "INPUT_MEDIA_WIDGET_NOT_ALLOWED" in message_text:
            global _widgets_allowed
            if _widgets_allowed:
                _widgets_allowed = False
                log.warning(
                    "Telegram does not allow widgets for this bot; "
                    "falling back to emoji markers"
                )
        else:
            log.warning(
                "send_widget failed: %s | html_len=%s gzip_len=%s",
                exc,
                len(html_text),
                len(compressed),
            )
        return None
    return None


async def _edit_rich(
    bot: Any,
    chat_id: int,
    message_id: int,
    html_text: str,
    reply_markup: Any = None,
) -> None:
    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            rich_message=InputRichMessage(html=html_text),
            reply_markup=reply_markup,
        )
    except TelegramRetryAfter as exc:
        await asyncio.sleep(exc.retry_after)
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc):
            log.debug("edit_rich: nothing to change (%s)", message_id)
            return
        # Раньше здесь был debug — в production причину 400 было не видно.
        log.warning(
            "edit_rich failed: %s | message_id=%s html_len=%s gzip_len=%s",
            exc,
            message_id,
            len(html_text),
            _gzip_size(html_text),
        )
    except Exception as exc:  # noqa: BLE001 - сообщение могли удалить
        log.warning("edit_rich crashed: %s | message_id=%s", exc, message_id)


@router.callback_query(F.data.startswith("e:"))
async def handle_explain(callback: CallbackQuery, api: ApiClient) -> None:
    """LLM-объяснение выбранного предложения (rich-сообщение)."""
    await callback.answer("Анализирую предложение…")
    if callback.message is None:
        return
    try:
        sentence_id = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        return

    try:
        explanation = await api.explain_sentence(
            callback.from_user.id, sentence_id
        )
    except ApiError as exc:
        log.warning("explain failed: %s", exc)
        await callback.message.answer("Не удалось получить разбор предложения.")
        return

    if not (explanation or "").strip():
        await callback.message.answer("Разбор пустой, попробуйте позже.")
        return

    body = build_explanation_html(explanation)
    plain_body = build_explanation_plain(explanation)
    result = await _send_rich(
        callback.message,
        body,
        plain_text=plain_body,
        reply_parameters=ReplyParameters(
            message_id=callback.message.message_id,
            allow_sending_without_reply=True,
        ),
    )
    if result.message is None and not result.plain:
        # Повтор без reply_parameters: причина могла быть в них.
        await _send_rich(callback.message, body, plain_text=plain_body)


async def _apply_updates(bot: Any, chat_id: int, token: int) -> None:
    """Перерисовывает сообщения с учётом переводов и разбора."""
    state = _paragraphs.get(chat_id)
    if state is None or state.token != token:
        return
    async with state.lock:
        if _paragraphs.get(chat_id) is not state or state.token != token:
            return
        for sentence_id, message_id in list(state.messages):
            sentence = state.sentence_data.get(sentence_id)
            if sentence is None:
                continue
            if sentence_id in state.plain:
                # Сообщение ушло простым текстом: конвертация text↔rich через
                # edit не гарантирована, поэтому не тратим запросы.
                continue
            html_text = build_sentence_html(
                sentence,
                state.translations.get(sentence_id),
                state.structures.get(sentence_id),
                state.display,
                state.chunks,
                state.analysis,
            )
            if state.rendered.get(sentence_id) == html_text:
                continue
            state.rendered[sentence_id] = html_text
            await _edit_rich(
                bot,
                chat_id,
                message_id,
                html_text,
                sentence_keyboard(sentence_id),
            )
            await asyncio.sleep(0.03)


async def _show_paragraph(
    message: Message,
    api: ApiClient,
    tg_id: int,
    book_id: int,
    paragraph: int,
) -> None:
    chat_id = message.chat.id
    token = _state_tokens.get(chat_id, 0) + 1
    _state_tokens[chat_id] = token

    for task in (
        _translation_tasks.pop(chat_id, None),
        _structure_tasks.pop(chat_id, None),
    ):
        if task is not None:
            task.cancel()

    previous = _paragraphs.pop(chat_id, None)
    old_ids: list[int] = []
    if previous is not None:
        old_ids.extend(msg_id for _, msg_id in previous.messages)
        if previous.header_id is not None:
            old_ids.append(previous.header_id)
        if previous.nav_id is not None:
            old_ids.append(previous.nav_id)

    try:
        data = await api.paragraph(tg_id, book_id, paragraph)
    except ApiError as exc:
        log.warning("paragraph failed: %s", exc)
        if previous is not None:
            _paragraphs[chat_id] = previous
        if exc.status_code == 403:
            await message.answer(_not_linked_text())
        else:
            await message.answer("Не удалось загрузить абзац.")
        return

    await _delete_messages(message.bot, chat_id, old_ids)

    display = _effective_display(data.get("structure_display"))
    state = ParagraphState(
        book_id=book_id,
        paragraph=paragraph,
        token=token,
        display=display,
        analysis=data.get("structure_analysis") or "off",
        chunks=bool(data.get("structure_chunks")),
        model=data.get("structure_model"),
    )

    header = await _send(
        message,
        build_header(
            data.get("book_name") or "",
            paragraph,
            data.get("min_paragraph"),
            data.get("max_paragraph"),
        ),
    )
    state.header_id = header.message_id if header else None

    sentences = data.get("sentences") or []
    missing_translation = False
    for sentence in sentences:
        sentence_id = int(sentence.get("id"))
        translation = sentence.get("translation")
        state.sentence_data[sentence_id] = sentence
        if translation:
            state.translations[sentence_id] = translation
        else:
            missing_translation = True

    if display == "colors":
        # Виджет нельзя редактировать: сначала добираем перевод и разбор,
        # затем отправляем сразу готовые цветные сообщения.
        if missing_translation:
            try:
                state.translations.update(
                    await api.translate_paragraph(tg_id, book_id, paragraph)
                )
            except Exception as exc:  # noqa: BLE001 - некритично для чтения
                log.warning("translate for widget failed: %s", exc)
        if state.model:
            try:
                payload = await api.structures(
                    tg_id, book_id, paragraph, state.model
                )
                state.structures.update(
                    {
                        int(key): value
                        for key, value in (
                            payload.get("structures") or {}
                        ).items()
                    }
                )
            except Exception as exc:  # noqa: BLE001 - покажем без разбора
                log.warning("structure for widget failed: %s", exc)

        for sentence in sentences:
            sentence_id = int(sentence.get("id"))
            translation = state.translations.get(sentence_id)
            structure = state.structures.get(sentence_id)
            widget_html, _height = build_sentence_widget(
                sentence, translation, structure, state.chunks
            )
            sent = await _send_widget(
                message,
                widget_html,
                reply_markup=sentence_keyboard(sentence_id),
            )
            if sent is None:
                # Запасной вариант: rich-сообщение с эмодзи-метками.
                result = await _send_rich(
                    message,
                    build_sentence_html(
                        sentence, translation, structure, "emoji",
                        state.chunks, state.analysis,
                    ),
                    plain_text=build_sentence_plain(sentence, translation),
                    reply_markup=sentence_keyboard(sentence_id),
                )
                sent = result.message
                if sent is not None and result.plain:
                    state.plain.add(sentence_id)
            if sent is not None:
                state.messages.append((sentence_id, sent.message_id))
    else:
        for sentence in sentences:
            sentence_id = int(sentence.get("id"))
            translation = state.translations.get(sentence_id)
            html_text = build_sentence_html(
                sentence, translation, None, display,
                state.chunks, state.analysis,
            )
            result = await _send_rich(
                message,
                html_text,
                plain_text=build_sentence_plain(sentence, translation),
                reply_markup=sentence_keyboard(sentence_id),
            )
            sent = result.message
            if sent is not None:
                state.messages.append((sentence_id, sent.message_id))
                if result.plain:
                    state.plain.add(sentence_id)
                else:
                    state.rendered[sentence_id] = html_text

    nav = await _send(
        message,
        "⬇️ Навигация",
        reply_markup=reading_keyboard(
            book_id,
            paragraph,
            data.get("min_paragraph"),
            data.get("max_paragraph"),
        ),
    )
    state.nav_id = nav.message_id if nav else None
    _paragraphs[chat_id] = state

    try:
        await api.save_position(tg_id, book_id, paragraph)
    except ApiError as exc:
        log.warning("save_position failed: %s", exc)

    if missing_translation and display != "colors":
        _translation_tasks[chat_id] = asyncio.create_task(
            _fill_translations(message.bot, api, tg_id, chat_id, token)
        )
    if (
        display not in ("off", "colors")
        or state.chunks
        or state.analysis not in ("", "off")
    ):
        if state.model and state.messages:
            _structure_tasks[chat_id] = asyncio.create_task(
                _fill_structures(message.bot, api, tg_id, chat_id, token)
            )


async def _fill_translations(
    bot: Any, api: ApiClient, tg_id: int, chat_id: int, token: int
) -> None:
    """Догружает перевод абзаца и обновляет сообщения через edit."""
    state = _paragraphs.get(chat_id)
    if state is None or state.token != token:
        return

    try:
        translations = await api.translate_paragraph(
            tg_id, state.book_id, state.paragraph
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001 - фоновая задача не должна падать
        log.warning("translate failed: %s", exc)
        _translation_tasks.pop(chat_id, None)
        return

    if _paragraphs.get(chat_id) is not state or state.token != token:
        return
    state.translations.update(translations)
    await _apply_updates(bot, chat_id, token)
    _translation_tasks.pop(chat_id, None)


async def _fill_structures(
    bot: Any, api: ApiClient, tg_id: int, chat_id: int, token: int
) -> None:
    """Считает синтаксический разбор и дописывает его через edit."""
    state = _paragraphs.get(chat_id)
    if state is None or state.token != token:
        return

    try:
        payload = await api.structures(
            tg_id, state.book_id, state.paragraph, state.model
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001 - фоновая задача не должна падать
        log.warning("structure failed: %s", exc)
        _structure_tasks.pop(chat_id, None)
        return

    if _paragraphs.get(chat_id) is not state or state.token != token:
        return
    structures = {
        int(key): value
        for key, value in (payload.get("structures") or {}).items()
    }
    state.structures.update(structures)
    if payload.get("model"):
        state.model = payload["model"]
    if payload.get("display"):
        state.display = _effective_display(payload.get("display"))
    if payload.get("analysis"):
        state.analysis = payload.get("analysis")
    if payload.get("chunks") is not None:
        state.chunks = bool(payload.get("chunks"))
    await _apply_updates(bot, chat_id, token)
    _structure_tasks.pop(chat_id, None)


@router.message(F.document)
async def handle_book_document(message: Message, api: ApiClient) -> None:
    """Импортирует книгу из присланного документа .txt/.fb2/.epub."""
    document = message.document
    if document is None:
        return

    filename = document.file_name or ""
    if not filename.lower().endswith(_BOOK_EXTENSIONS):
        await message.answer(
            "Поддерживаются только файлы книг .txt, .fb2 и .epub."
        )
        return
    if document.file_size and document.file_size > _BOOK_IMPORT_LIMIT:
        await message.answer("Файл слишком большой (максимум 20 МБ).")
        return

    tg_id = message.from_user.id
    buffer = BytesIO()
    try:
        await message.bot.download(document, destination=buffer)
    except Exception as exc:  # noqa: BLE001 - ошибки Telegram/сети
        log.warning("document download failed: %s", exc)
        await message.answer("Не удалось загрузить файл из Telegram.")
        return

    content = buffer.getvalue()
    if not content:
        await message.answer("Файл пустой.")
        return

    try:
        result = await api.import_book(tg_id, filename, content)
    except ApiError as exc:
        log.warning("book import failed: %s", exc)
        if exc.status_code == 403:
            await message.answer(_not_linked_text())
        elif exc.status_code in (400, 413):
            await message.answer(
                f"Не удалось импортировать книгу: {exc.detail}"
            )
        else:
            await message.answer(
                "Не удалось импортировать книгу. Попробуйте позже."
            )
        return

    book_name = html_escape(str(result.get("book_name") or "Без названия"))
    paragraphs = int(result.get("paragraphs") or 0)
    sentences = int(result.get("sentences") or 0)
    await message.answer(
        f"Книга «{book_name}» добавлена.\n"
        f"Абзацев: {paragraphs}, предложений: {sentences}."
    )
    await _send_books(message, api, tg_id)


@router.message(F.text, F.text.regexp(_LINK_CODE_RE))
async def handle_bare_code(message: Message, api: ApiClient) -> None:
    """Принимает код привязки, отправленный без команды /link."""
    await _confirm_link(
        message, api, message.from_user.id, message.text.strip()
    )


@router.message()
async def handle_unknown(message: Message) -> None:
    await message.answer(
        "Не понял сообщение. Используйте /books или /help.",
        reply_markup=back_to_books_keyboard(),
    )
