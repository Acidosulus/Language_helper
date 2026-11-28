"""Обработчики команд и кнопок бота.

Чтение устроено так: заголовок абзаца — отдельное сообщение, затем по одному
сообщению на предложение (английский текст, скрытый перевод, слова на
изучении, кнопка озвучки), в конце — сообщение с навигацией по абзацам.

Перевод приходит лениво: если в кэше его нет, сообщения уходят сразу, а
фоновой задачей API догружает перевод, после чего сообщения обновляются
через edit.
"""

import asyncio
import logging
import re
from dataclasses import dataclass, field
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
    build_header,
    build_sentence_html,
)
from keyboards import (
    back_to_books_keyboard,
    books_keyboard,
    reading_keyboard,
    sentence_keyboard,
)

log = logging.getLogger(__name__)

router = Router(name="language-helper")

# Одноразовый код привязки (secrets.token_urlsafe(8) — ровно 11 символов).
_LINK_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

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
    display: str = "off"
    model: Optional[str] = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


_paragraphs: dict[int, ParagraphState] = {}
_state_tokens: dict[int, int] = {}
_translation_tasks: dict[int, asyncio.Task] = {}
_structure_tasks: dict[int, asyncio.Task] = {}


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


async def _delete_messages(bot: Any, chat_id: int, message_ids: list[int]) -> None:
    if not message_ids:
        return
    for start in range(0, len(message_ids), 100):
        chunk = message_ids[start : start + 100]
        try:
            await bot.delete_messages(chat_id=chat_id, message_ids=chunk)
        except Exception as exc:  # noqa: BLE001 - сообщения могли уже исчезнуть
            log.debug("delete_messages failed: %s", exc)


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
            "У вас пока нет книг. Добавьте книгу на сайте."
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
        "<code>/link КОД</code>, так и просто сообщением с кодом."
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
        callback.message, api, callback.from_user.id, int(book_id), int(paragraph)
    )


@router.callback_query(F.data.startswith("n:"))
async def handle_navigate(callback: CallbackQuery, api: ApiClient) -> None:
    await callback.answer()
    if callback.message is None:
        return
    _, book_id, paragraph = callback.data.split(":")
    await _show_paragraph(
        callback.message, api, callback.from_user.id, int(book_id), int(paragraph)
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


@router.callback_query(F.data.startswith("e:"))
async def _send_rich(
    message: Message,
    html_text: str,
    *,
    reply_markup: Any = None,
    reply_parameters: Optional[ReplyParameters] = None,
) -> Optional[Message]:
    rich = InputRichMessage(html=html_text)
    for _ in range(3):
        try:
            return await message.bot.send_rich_message(
                chat_id=message.chat.id,
                rich_message=rich,
                reply_markup=reply_markup,
                reply_parameters=reply_parameters,
            )
        except TelegramRetryAfter as exc:
            log.warning("Telegram flood limit, retry in %s s", exc.retry_after)
            await asyncio.sleep(exc.retry_after)
        except TelegramForbiddenError:
            return None
        except TelegramBadRequest as exc:
            log.warning("send_rich failed: %s", exc)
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
        log.debug("edit_rich failed: %s", exc)
    except Exception as exc:  # noqa: BLE001 - сообщение могли удалить
        log.debug("edit_rich crashed: %s", exc)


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
    sent = await _send_rich(
        callback.message,
        body,
        reply_parameters=ReplyParameters(
            message_id=callback.message.message_id,
            allow_sending_without_reply=True,
        ),
    )
    if sent is None:
        await _send_rich(callback.message, body)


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
            html_text = build_sentence_html(
                sentence,
                state.translations.get(sentence_id),
                state.structures.get(sentence_id),
                state.display,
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

    display = data.get("structure_display") or "off"
    state = ParagraphState(
        book_id=book_id,
        paragraph=paragraph,
        token=token,
        display=display,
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

    missing_translation = False
    for sentence in data.get("sentences") or []:
        sentence_id = int(sentence.get("id"))
        translation = sentence.get("translation")
        state.sentence_data[sentence_id] = sentence
        if translation:
            state.translations[sentence_id] = translation
        else:
            missing_translation = True

        html_text = build_sentence_html(sentence, translation, None, display)
        sent = await _send_rich(
            message,
            html_text,
            reply_markup=sentence_keyboard(sentence_id),
        )
        if sent is not None:
            state.messages.append((sentence_id, sent.message_id))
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

    if missing_translation:
        _translation_tasks[chat_id] = asyncio.create_task(
            _fill_translations(message.bot, api, tg_id, chat_id, token)
        )
    if display != "off" and state.model and state.messages:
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
        state.display = payload["display"]
    await _apply_updates(bot, chat_id, token)
    _structure_tasks.pop(chat_id, None)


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
