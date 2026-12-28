from sqlalchemy import (
    Boolean,
    Integer,
    Float,
    Text,
    String,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    TIMESTAMP,
    BigInteger,
    LargeBinary,
    DateTime,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship, Mapped, mapped_column

from typing import Optional, List
from datetime import datetime

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    # Mapped[int] подразумевает NOT NULL, primary_key настраиваем в mapped_column
    user_id: Mapped[int] = mapped_column(primary_key=True)

    # Mapped[Optional[str]] = mapped_column(Text) -> это эквивалент Column(Text, nullable=True)
    name: Mapped[Optional[str]] = mapped_column(Text, unique=True)
    # Mapped[str] без Optional -> это эквивалент Column(..., nullable=False)
    uuid: Mapped[str] = mapped_column(String)

    hashed_password: Mapped[Optional[str]] = mapped_column(Text)

    # Relations
    # lazy="select" является значением по умолчанию, его можно не писать явно,
    # но я оставил комментарии для ясности.

    # Примечание: Класс "Book" должен быть определен (или импортирован),
    # чтобы связь работала, либо используйте строковое имя "Book" во всех местах.
    books: Mapped[List["Book"]] = relationship(back_populates="user")

    phrases: Mapped[List["Phrase"]] = relationship(back_populates="user")

    syllables: Mapped[List["Syllable"]] = relationship(back_populates="user")

    def __repr__(self):
        return f"<User(id={self.user_id}, name='{self.name}')>"


class Phrase(Base):
    __tablename__ = "phrases"

    id_phrase: Mapped[int] = mapped_column(primary_key=True)
    phrase: Mapped[Optional[str]] = mapped_column(Text)
    translation: Mapped[Optional[str]] = mapped_column(Text)
    show_count: Mapped[Optional[int]] = mapped_column(Integer)
    ready: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id"))
    last_view: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP)
    dt: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP)

    user: Mapped["User"] = relationship(
        back_populates="phrases", lazy="selectin"
    )

    def __repr__(self):
        return f"<Phrase(id={self.id_phrase}, phrase='{self.phrase}' translation='{self.translation}')>"


class Syllable(Base):
    __tablename__ = "syllables"

    # В оригинале: nullable=False, unique=True
    word: Mapped[str] = mapped_column(Text, unique=True)
    transcription: Mapped[Optional[str]] = mapped_column(Text)
    translations: Mapped[Optional[str]] = mapped_column(Text)
    examples: Mapped[Optional[str]] = mapped_column(Text)
    show_count: Mapped[Optional[int]] = mapped_column(Integer)
    ready: Mapped[Optional[int]] = mapped_column(Integer)
    last_view: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP)
    syllable_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL")
    )

    user: Mapped["User"] = relationship(back_populates="syllables")
    paragraphs: Mapped[List["SyllableParagraph"]] = relationship(
        back_populates="syllable",
        order_by="SyllableParagraph.sequence",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<Syllable(id={self.syllable_id}, word='{self.word}')>"


class SyllableParagraph(Base):
    __tablename__ = "syllables_paragraphs"

    rowid: Mapped[int] = mapped_column(primary_key=True)

    syllable_id: Mapped[int] = mapped_column(
        ForeignKey("syllables.syllable_id", ondelete="CASCADE")
    )

    example: Mapped[Optional[str]] = mapped_column(Text)
    translate: Mapped[Optional[str]] = mapped_column(Text)
    sequence: Mapped[Optional[int]] = mapped_column(Integer)

    syllable: Mapped["Syllable"] = relationship(back_populates="paragraphs")

    def __repr__(self):
        return f"<SyllableParagraph(id={self.paragraph_id}, syllable_id={self.syllable_id}, sequence={self.sequence})>"


class Book(Base):
    __tablename__ = "books"

    id_book: Mapped[int] = mapped_column(primary_key=True)
    book_name: Mapped[str] = mapped_column(Text, nullable=False)
    current_paragraph: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id"), nullable=False
    )
    dt: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="books")
    sentences: Mapped[List["Sentence"]] = relationship(
        back_populates="book", cascade="all, delete-orphan"
    )


class Sentence(Base):
    __tablename__ = "sentences"

    id_sentence: Mapped[int] = mapped_column(primary_key=True)
    sentence: Mapped[str] = mapped_column(Text, nullable=False)
    id_book: Mapped[int] = mapped_column(
        ForeignKey("books.id_book"), nullable=False
    )
    id_paragraph: Mapped[int] = mapped_column(Integer, nullable=False)

    book: Mapped["Book"] = relationship(back_populates="sentences")


class ReadingJournal(Base):
    __tablename__ = "reading_journal"

    row_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id"), nullable=False
    )
    id_book: Mapped[int] = mapped_column(
        ForeignKey("books.id_book"), nullable=False
    )
    id_paragraph: Mapped[int] = mapped_column(Integer, nullable=False)
    dt: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=True)


class Tile(Base):
    __tablename__ = "hp_tiles"
    tile_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    hyperlink: Mapped[Optional[str]] = mapped_column(Text)
    onclick: Mapped[Optional[str]] = mapped_column(Text)
    icon: Mapped[str] = mapped_column(Text)
    color: Mapped[str] = mapped_column(Text)


class Page(Base):
    __tablename__ = "hp_pages"
    page_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    page_name: Mapped[str] = mapped_column(Text, nullable=False)
    index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    default: Mapped[int] = mapped_column(Integer, default=0, nullable=True)


class PageRows(Base):
    __tablename__ = "hp_page_rows"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    page_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    row_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    row_index: Mapped[int] = mapped_column(BigInteger, default=0)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)


class Row(Base):
    __tablename__ = "hp_rows"
    row_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    row_name: Mapped[str] = mapped_column(Text, nullable=False)
    row_type: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    row_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class RowTile(Base):
    __tablename__ = "hp_row_tiles"
    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    row_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tile_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tile_index: Mapped[int] = mapped_column(BigInteger, default=0)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)


class TelegramLink(Base):
    """Связка аккаунта на сайте с аккаунтом Telegram (1:1)."""

    __tablename__ = "telegram_links"

    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    username: Mapped[Optional[str]] = mapped_column(Text)
    first_name: Mapped[Optional[str]] = mapped_column(Text)
    last_name: Mapped[Optional[str]] = mapped_column(Text)
    linked_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP)

    user: Mapped["User"] = relationship(lazy="selectin")

    def __repr__(self):
        return (
            f"<TelegramLink(tg_id={self.telegram_user_id}, "
            f"user_id={self.user_id})>"
        )


class TelegramLinkCode(Base):
    """Одноразовый код привязки Telegram, выдаваемый на сайте."""

    __tablename__ = "telegram_link_codes"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP)

    def __repr__(self):
        return f"<TelegramLinkCode(code='{self.code}', user_id={self.user_id})>"


class SentenceTranslation(Base):
    """Кэш перевода предложения. Ключ — предложение + язык."""

    __tablename__ = "sentence_translations"

    sentence_id: Mapped[int] = mapped_column(
        ForeignKey("sentences.id_sentence", ondelete="CASCADE"),
        primary_key=True,
    )
    lang: Mapped[str] = mapped_column(String(16), primary_key=True)
    # Хэш исходного текста: если предложение отредактировали, перевод устарел.
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[Optional[str]] = mapped_column(Text)
    model: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    def __repr__(self):
        return (
            f"<SentenceTranslation(sentence_id={self.sentence_id}, "
            f"lang={self.lang!r})>"
        )


class SentenceExplanation(Base):
    """Кэш LLM-разбора предложения (идиомы, структура, отсылки)."""

    __tablename__ = "sentence_explanations"

    sentence_id: Mapped[int] = mapped_column(
        ForeignKey("sentences.id_sentence", ondelete="CASCADE"),
        primary_key=True,
    )
    lang: Mapped[str] = mapped_column(String(16), primary_key=True)
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[Optional[str]] = mapped_column(Text)
    model: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    def __repr__(self):
        return (
            f"<SentenceExplanation(sentence_id={self.sentence_id}, "
            f"lang={self.lang!r})>"
        )


class SentenceAudio(Base):
    """Кэш озвучки предложения (mp3), чтобы не звать gTTS на каждый тап."""

    __tablename__ = "sentence_audio"

    sentence_id: Mapped[int] = mapped_column(
        ForeignKey("sentences.id_sentence", ondelete="CASCADE"),
        primary_key=True,
    )
    lang: Mapped[str] = mapped_column(String(16), primary_key=True)
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    def __repr__(self):
        return f"<SentenceAudio(sentence_id={self.sentence_id}, lang={self.lang!r})>"


class PhraseTranslation(Base):
    """Кэш перевода смысловых групп (предложение + фраза + язык)."""

    __tablename__ = "phrase_translations"

    sentence_id: Mapped[int] = mapped_column(
        ForeignKey("sentences.id_sentence", ondelete="CASCADE"),
        primary_key=True,
    )
    lang: Mapped[str] = mapped_column(String(16), primary_key=True)
    phrase_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    phrase: Mapped[str] = mapped_column(Text, nullable=False)
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[Optional[str]] = mapped_column(Text)
    model: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    def __repr__(self):
        return (
            f"<PhraseTranslation(sentence_id={self.sentence_id}, "
            f"phrase={self.phrase!r})>"
        )


class UserPreference(Base):
    """Пользовательские настройки разбора предложений."""

    __tablename__ = "user_preferences"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    structure_model: Mapped[Optional[str]] = mapped_column(Text)
    structure_display: Mapped[Optional[str]] = mapped_column(Text)
    structure_analysis: Mapped[Optional[str]] = mapped_column(Text)
    structure_chunks: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    # Отдельные настройки отображения для браузерного ридера (не Telegram).
    web_structure_display: Mapped[Optional[str]] = mapped_column(Text)
    web_structure_analysis: Mapped[Optional[str]] = mapped_column(Text)
    web_structure_chunks: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    # Slug выбранного словаря для браузерного ридера ("" — не использовать,
    # NULL — выбрать первый доступный словарь по умолчанию).
    web_dictionary: Mapped[Optional[str]] = mapped_column(Text)
    web_click_select: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    web_reading_sparkles: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    web_reading_hover: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    web_click_underline: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    # Озвучка по клику вместо кнопки.
    web_click_tts: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    web_popup_word_tts: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    # Выводить слова на изучении (перевод и транскрипцию) после абзаца.
    web_study_words_after_paragraph: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    # Показывать диалоги в стиле русской типографики (тире вместо кавычек).
    web_russian_dialogues: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    # Настройки эффектов чтения (искры и подсветка при наведении).
    web_sparkle_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="2"
    )
    web_sparkle_interval: Mapped[float] = mapped_column(
        Float, nullable=False, server_default="5"
    )
    web_sparkle_duration: Mapped[float] = mapped_column(
        Float, nullable=False, server_default="1.6"
    )
    web_sparkle_brightness: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="100"
    )
    web_hover_duration: Mapped[float] = mapped_column(
        Float, nullable=False, server_default="0.45"
    )
    web_hover_brightness: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="100"
    )
    # Общая для бота и сайта модель перевода: deepseek | opus.
    translation_model: Mapped[Optional[str]] = mapped_column(Text)
    # Способ ввода морфем в тренировке: boundary | fields.
    web_morphology_input_mode: Mapped[Optional[str]] = mapped_column(Text)
    # Журналирование переходов по плиткам и поисковых запросов (сайт).
    log_tile_clicks: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    log_search_queries: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    def __repr__(self):
        return (
            f"<UserPreference(user_id={self.user_id}, "
            f"model={self.structure_model!r})"
        )


class Dictionary(Base):
    """Импортированный словарь (набор словарных статей)."""

    __tablename__ = "dictionaries"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[Optional[str]] = mapped_column(Text)
    target_language: Mapped[Optional[str]] = mapped_column(Text)
    version: Mapped[Optional[str]] = mapped_column(Text)
    format: Mapped[Optional[str]] = mapped_column(Text)
    format_version: Mapped[Optional[str]] = mapped_column(Text)
    source: Mapped[Optional[str]] = mapped_column(Text)
    entry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    meta: Mapped[Optional[dict]] = mapped_column(JSONB)
    imported_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )

    def __repr__(self):
        return f"<Dictionary(id={self.id}, slug='{self.slug}')>"


class DictionaryEntry(Base):
    """Словарная статья (лемма + часть речи) из импортированного словаря."""

    __tablename__ = "dictionary_entries"

    dictionary_id: Mapped[int] = mapped_column(
        ForeignKey("dictionaries.id", ondelete="CASCADE"), primary_key=True
    )
    entry_id: Mapped[int] = mapped_column("id", BigInteger, primary_key=True)
    lemma: Mapped[str] = mapped_column(Text, nullable=False)
    lemma_key: Mapped[str] = mapped_column(Text, nullable=False)
    pos: Mapped[str] = mapped_column(Text, nullable=False)
    freq_rank: Mapped[Optional[int]] = mapped_column(Integer)
    ipa: Mapped[Optional[str]] = mapped_column(Text)
    ipa_uk: Mapped[Optional[str]] = mapped_column(Text)
    ipa_us: Mapped[Optional[str]] = mapped_column(Text)
    sound_note: Mapped[Optional[str]] = mapped_column(Text)
    example: Mapped[Optional[str]] = mapped_column(Text)
    example_translation: Mapped[Optional[str]] = mapped_column(Text)
    primary_sense: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    translation_source: Mapped[str] = mapped_column(Text, nullable=False)
    enriched: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )

    __table_args__ = (
        Index("ix_dictionary_entries_lookup", "dictionary_id", "lemma_key"),
    )

    def __repr__(self):
        return (
            f"<DictionaryEntry(dictionary_id={self.dictionary_id}, "
            f"id={self.entry_id}, lemma='{self.lemma}', pos='{self.pos}')>"
        )


class DictionarySense(Base):
    """Значение (перевод) словарной статьи."""

    __tablename__ = "dictionary_senses"

    dictionary_id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        "entry_id", BigInteger, primary_key=True
    )
    ord: Mapped[int] = mapped_column(Integer, primary_key=True)
    translation: Mapped[str] = mapped_column(Text, nullable=False)
    translation_key: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["dictionary_id", "entry_id"],
            ["dictionary_entries.dictionary_id", "dictionary_entries.id"],
            ondelete="CASCADE",
        ),
        Index(
            "ix_dictionary_senses_translation_key",
            "dictionary_id",
            "translation_key",
        ),
    )


class DictionaryForm(Base):
    """Словоформа, отсылающая к словарной статье (например, went -> go)."""

    __tablename__ = "dictionary_forms"

    dictionary_id: Mapped[int] = mapped_column(primary_key=True)
    form_key: Mapped[str] = mapped_column(Text, primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        "entry_id", BigInteger, primary_key=True
    )
    form: Mapped[str] = mapped_column(Text, primary_key=True)
    tags: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["dictionary_id", "entry_id"],
            ["dictionary_entries.dictionary_id", "dictionary_entries.id"],
            ondelete="CASCADE",
        ),
        Index("ix_dictionary_forms_form_key", "dictionary_id", "form_key"),
    )


class UserIcon(Base):
    __tablename__ = "user_icons"

    filename: Mapped[str] = mapped_column(Text, primary_key=True)
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    image: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class UserUsageLog(Base):
    """Журнал операций пользователя: разбор и запросы к LLM."""

    __tablename__ = "user_usage_log"

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    # structure | translation | phrase_translation | explanation
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[Optional[str]] = mapped_column(Text)
    model: Mapped[Optional[str]] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    output_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    reasoning_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    def __repr__(self):
        return (
            f"<UserUsageLog(user_id={self.user_id}, kind={self.kind!r}, "
            f"duration_ms={self.duration_ms})>"
        )


class TrainingAttempt(Base):
    """Ответ пользователя в разделе тренировок."""

    __tablename__ = "training_attempts"
    __table_args__ = (
        Index(
            "ix_training_attempts_user_created",
            "user_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    # Раздел тренировок: пока только morphology.
    section: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="morphology"
    )
    word: Mapped[str] = mapped_column(Text, nullable=False)
    # Список морфем: [{"text": "...", "type": "root"}, ...].
    user_answer: Mapped[list] = mapped_column(JSONB, nullable=False)
    correct_answer: Mapped[list] = mapped_column(JSONB, nullable=False)
    correct_percent: Mapped[float] = mapped_column(
        Float, nullable=False, default=0
    )
    grade: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    feedback: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    def __repr__(self):
        return (
            f"<TrainingAttempt(id={self.id}, user_id={self.user_id}, "
            f"word={self.word!r}, grade={self.grade})>"
        )


class TileClickLog(Base):
    """Журнал переходов по плиткам стартовой страницы."""

    __tablename__ = "tile_click_log"
    __table_args__ = (
        Index(
            "ix_tile_click_log_user_created",
            "user_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    # Плитка могла быть удалена — храним id и снимок названия/ссылки.
    tile_id: Mapped[Optional[int]] = mapped_column(Integer)
    tile_name: Mapped[Optional[str]] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    def __repr__(self):
        return (
            f"<TileClickLog(id={self.id}, user_id={self.user_id}, "
            f"url={self.url!r})>"
        )


class SearchQueryLog(Base):
    """Журнал поисковых запросов пользователя."""

    __tablename__ = "search_query_log"
    __table_args__ = (
        Index(
            "ix_search_query_log_user_created",
            "user_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    # google | yandex | youtube | wikipedia (или иной ключ поисковика).
    engine: Mapped[str] = mapped_column(Text, nullable=False)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    def __repr__(self):
        return (
            f"<SearchQueryLog(id={self.id}, user_id={self.user_id}, "
            f"engine={self.engine!r}, query={self.query!r})>"
        )


class UserFile(Base):
    """Файл или папка пользователя; содержимое файлов хранится в БД."""

    __tablename__ = "user_files"
    __table_args__ = (
        Index(
            "ix_user_files_user_parent",
            "user_id",
            "parent_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    parent_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("user_files.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    is_folder: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    content: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    size: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    mime_type: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )

    def __repr__(self):
        return (
            f"<UserFile(id={self.id}, user_id={self.user_id}, "
            f"parent_id={self.parent_id}, name={self.name!r}, "
            f"is_folder={self.is_folder})>"
        )
