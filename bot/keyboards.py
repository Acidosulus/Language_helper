"""Inline-клавиатуры бота."""

from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def books_keyboard(books: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for book in books:
        paragraph = book.get("current_paragraph")
        if paragraph is None:
            paragraph = book.get("Min_Paragraph_Number") or 0
        builder.button(
            text=book.get("book_name") or f"Книга {book.get('id_book')}",
            callback_data=f"b:{book['id_book']}:{paragraph}",
        )
        builder.button(
            text="🗑 Удалить",
            callback_data=f"d:{book['id_book']}",
        )
    builder.adjust(2)
    return builder.as_markup()


def reading_keyboard(
    book_id: int, paragraph: int, min_p: int | None, max_p: int | None
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if min_p is None or paragraph > min_p:
        builder.button(
            text="◀ Назад",
            callback_data=f"n:{book_id}:{max((min_p or 0), paragraph - 1)}",
        )
    if max_p is None or paragraph < max_p:
        builder.button(
            text="Вперёд ▶",
            callback_data=f"n:{book_id}:{min((max_p or paragraph + 1), paragraph + 1)}",
        )
    builder.button(text="📚 Книги", callback_data="l")
    builder.button(text="🗑 Удалить книгу", callback_data=f"d:{book_id}")
    builder.adjust(2, 1, 1)
    return builder.as_markup()


def delete_confirm_keyboard(book_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Да, удалить", callback_data=f"dy:{book_id}"
                ),
                InlineKeyboardButton(text="Отмена", callback_data="l"),
            ]
        ]
    )


def sentence_keyboard(sentence_id: int) -> InlineKeyboardMarkup:
    """Кнопки одного предложения: озвучка и LLM-разбор."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔊 Озвучить", callback_data=f"t:{sentence_id}"
                ),
                InlineKeyboardButton(
                    text="💡 Объяснить", callback_data=f"e:{sentence_id}"
                ),
            ]
        ]
    )


def back_to_books_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📚 Книги", callback_data="l")]
        ]
    )
