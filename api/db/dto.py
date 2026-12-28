from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict, model_validator


class Phrase(BaseModel):
    id_phrase: Optional[int] = None
    phrase: str
    translation: str = ""
    show_count: int = 0
    ready: int = 0
    user_id: Optional[int] = None
    last_view: Optional[datetime] = None
    dt: Optional[datetime] = None

    class Config:
        from_attributes = True
        populate_by_name = True


class SyllableParagraph(BaseModel):
    paragraph_id: Optional[int] = Field(default=None, alias="paragraph_id")
    example: Optional[str] = None
    translate: Optional[str] = None
    sequence: Optional[int] = None
    syllable_id: Optional[int] = None

    class Config:
        from_attributes = True
        populate_by_name = True


class Syllable(BaseModel):
    syllable_id: Optional[int] = Field(default=None, alias="syllable_id")
    word: str
    transcription: Optional[str] = None
    translations: Optional[str] = None
    examples: Optional[str] = None
    show_count: Optional[int] = 0
    ready: Optional[int] = 0
    last_view: Optional[datetime] = None
    user_id: Optional[int] = None
    paragraphs: list[SyllableParagraph]

    class Config:
        from_attributes = True
        populate_by_name = True


class SentenceDTO(BaseModel):
    id_sentence: Optional[int] = Field(default=None, alias="id_sentence")
    sentence: str
    id_book: int
    id_paragraph: int

    class Config:
        from_attributes = True
        populate_by_name = True


class BookStructuresIn(BaseModel):
    id_book: int
    id_paragraph: int
    model: Optional[str] = None


class DictionaryOut(BaseModel):
    id: int
    slug: str
    label: str
    language: Optional[str] = None
    target_language: Optional[str] = None
    version: Optional[str] = None
    format: Optional[str] = None
    source: Optional[str] = None
    entry_count: int = 0
    imported_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class DictionarySenseOut(BaseModel):
    ord: int
    translation: str


class DictionaryEntryOut(BaseModel):
    id: int
    lemma: str
    pos: str
    freq_rank: Optional[int] = None
    ipa: Optional[str] = None
    ipa_uk: Optional[str] = None
    ipa_us: Optional[str] = None
    sound_note: Optional[str] = None
    example: Optional[str] = None
    example_translation: Optional[str] = None
    primary_sense: int = 0
    translation_source: Optional[str] = None
    enriched: int = 0
    senses: list[DictionarySenseOut] = Field(default_factory=list)


class DictionaryFormOut(BaseModel):
    form: str
    tags: str


class DictionaryLookupOut(BaseModel):
    dictionary: DictionaryOut
    word: str
    normalized: str
    source: str = "none"
    matched_forms: list[DictionaryFormOut] = Field(default_factory=list)
    entries: list[DictionaryEntryOut] = Field(default_factory=list)


class DictionaryAddSyllableIn(BaseModel):
    word: str
    dictionary: Optional[str] = None


class BookStructuresOut(BaseModel):
    model: Optional[str] = None
    display: str = "off"
    analysis: str = "off"
    chunks: bool = False
    dictionary: Optional[DictionaryOut] = None
    click_select: bool = False
    reading_sparkles: bool = False
    reading_hover: bool = False
    click_underline: bool = False
    click_tts: bool = False
    popup_word_tts: bool = False
    study_words_after_paragraph: bool = False
    russian_dialogues: bool = False
    sparkle_count: int = 2
    sparkle_interval: float = 5.0
    sparkle_duration: float = 1.6
    sparkle_brightness: int = 100
    hover_duration: float = 0.45
    hover_brightness: int = 100
    structures: dict[int, dict] = Field(default_factory=dict)


class BookTranslationIn(BaseModel):
    id_sentence: int


class BookTranslationOut(BaseModel):
    id_sentence: int
    translation: Optional[str] = None


class BookExplainIn(BaseModel):
    id_sentence: int


class BookExplainOut(BaseModel):
    explanation: str


class PhraseTranslationsIn(BaseModel):
    id_sentence: int
    phrases: list[str] = Field(default_factory=list)


class PhraseTranslationsOut(BaseModel):
    translations: dict[str, str] = Field(default_factory=dict)


class BookDTO(BaseModel):
    id_book: Optional[int] = Field(default=None, alias="id_book")
    book_name: str
    current_paragraph: Optional[int] = None
    user_id: int
    dt: Optional[datetime] = None

    # Вложенный список DTO для связи relationship
    sentences: list[SentenceDTO] = Field(default_factory=list)

    class Config:
        from_attributes = True
        populate_by_name = True


class BookWithStatsDTO(BaseModel):
    id_book: int
    book_name: str
    dt: Optional[datetime] = None
    current_paragraph: Optional[int] = None
    user_id: int

    # Поля из label(...)
    Min_Paragraph_Number: Optional[int] = None
    Max_Paragraph_Number: Optional[int] = None
    paragraphs_read_24h: int = (
        0  # Количество прочитанных параграфов за последние 24 часа
    )

    # Вычисляемое поле, включаемое в сериализацию как обычное поле
    read_percentage: float = 0

    @model_validator(mode="after")
    def _validate(self) -> "BookWithStatsDTO":
        if (
            self.Min_Paragraph_Number is not None
            and self.Max_Paragraph_Number is not None
            and self.current_paragraph is not None
        ):
            self.read_percentage = (
                (self.current_paragraph - self.Min_Paragraph_Number)
                * 100
                / (self.Max_Paragraph_Number - self.Min_Paragraph_Number)
            )
        else:
            self.read_percentage = 0
        return self

    model_config = ConfigDict(from_attributes=True)


class BookPositionIn(BaseModel):
    id_book: int
    id_new_paragraph: int


class BookImportOut(BaseModel):
    id_book: int
    book_name: str
    paragraphs: int
    sentences: int


class BookRenameIn(BaseModel):
    book_name: str


class BookRenameOut(BaseModel):
    status: str = "ok"
    id_book: int
    book_name: str


class BookProgressPoint(BaseModel):
    date: str
    paragraph: Optional[int] = None
    progress_percent: float = 0


class BookDetailsOut(BaseModel):
    id_book: int
    book_name: str
    created_at: Optional[datetime] = None
    last_read_at: Optional[datetime] = None
    current_paragraph: Optional[int] = None
    min_paragraph: Optional[int] = None
    max_paragraph: Optional[int] = None
    total_paragraphs: int = 0
    sentence_count: int = 0
    progress_percent: float = 0
    paragraphs_read_24h: int = 0
    progress_by_date: list[BookProgressPoint] = Field(default_factory=list)


class RepeatedToday(BaseModel):
    count: int | None


class SyllablesInTextIn(BaseModel):
    text: str


# ----- Home page tiles DTOs -----
class TileDTO(BaseModel):
    tile_id: Optional[int] = None
    name: str
    hyperlink: Optional[str] = None
    onclick: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None

    class Config:
        from_attributes = True
        populate_by_name = True


class TileCreateIn(BaseModel):
    row_id: int
    tile_index: int = 1
    name: str
    hyperlink: Optional[str] = None
    onclick: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None


class TileUpdateIn(BaseModel):
    tile_id: int
    name: Optional[str] = None
    hyperlink: Optional[str] = None
    onclick: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None


class RowTileOrderIn(BaseModel):
    row_id: int
    tile_id: int
    tile_index: int


class SyllableId(BaseModel):
    syllable_id: int


# ----- Telegram integration DTOs -----
class TelegramLinkCodeOut(BaseModel):
    code: str
    deep_link: Optional[str] = None
    expires_at: datetime


class TelegramLinkStatusOut(BaseModel):
    linked: bool
    telegram_username: Optional[str] = None
    telegram_first_name: Optional[str] = None
    linked_at: Optional[datetime] = None


class TelegramConfirmIn(BaseModel):
    code: str
    telegram_user_id: int
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None


class TelegramConfirmOut(BaseModel):
    status: str
    user_name: Optional[str] = None


class TelegramUnlinkIn(BaseModel):
    telegram_user_id: int


class TelegramContextOut(BaseModel):
    linked: bool
    user_name: Optional[str] = None
    books: list[BookWithStatsDTO] = Field(default_factory=list)


class TelegramStudyWord(BaseModel):
    """Компактное слово на изучении для бота (без примеров)."""

    word: str
    transcription: Optional[str] = None
    translations: Optional[str] = None


class TelegramSentenceOut(BaseModel):
    """Одно предложение абзаца: текст, кэшированный перевод и слова."""

    id: int
    text: str
    translation: Optional[str] = None
    study_words: list[TelegramStudyWord] = Field(default_factory=list)


class TelegramParagraphOut(BaseModel):
    book_id: int
    book_name: str
    paragraph: int
    min_paragraph: Optional[int] = None
    max_paragraph: Optional[int] = None
    current_paragraph: Optional[int] = None
    sentences: list[TelegramSentenceOut] = Field(default_factory=list)
    # Пользовательские настройки разбора (если не заданы — значения по умолчанию).
    structure_model: Optional[str] = None
    structure_display: Optional[str] = None
    structure_analysis: Optional[str] = None
    structure_chunks: bool = False


class StructureSettingsIn(BaseModel):
    model: Optional[str] = None
    display: Optional[str] = None
    analysis: Optional[str] = None
    chunks: Optional[bool] = None
    web_display: Optional[str] = None
    web_analysis: Optional[str] = None
    web_chunks: Optional[bool] = None
    dictionary: Optional[str] = None
    web_click_select: Optional[bool] = None
    web_reading_sparkles: Optional[bool] = None
    web_reading_hover: Optional[bool] = None
    web_click_underline: Optional[bool] = None
    web_click_tts: Optional[bool] = None
    web_popup_word_tts: Optional[bool] = None
    web_study_words_after_paragraph: Optional[bool] = None
    web_russian_dialogues: Optional[bool] = None
    web_sparkle_count: Optional[int] = None
    web_sparkle_interval: Optional[float] = None
    web_sparkle_duration: Optional[float] = None
    web_sparkle_brightness: Optional[int] = None
    web_hover_duration: Optional[float] = None
    web_hover_brightness: Optional[int] = None
    translation_model: Optional[str] = None
    web_morphology_input_mode: Optional[str] = None
    log_tile_clicks: Optional[bool] = None
    log_search_queries: Optional[bool] = None


class StructureDisplayOut(BaseModel):
    id: str
    label: str
    web: bool
    telegram: bool
    web_inline: bool = False
    web_analysis: bool = False


class StructureSettingsOut(BaseModel):
    model: Optional[str] = None
    display: Optional[str] = None
    analysis: Optional[str] = None
    chunks: bool = False
    web_display: Optional[str] = None
    web_analysis: Optional[str] = None
    web_chunks: bool = False
    dictionary: str = ""
    dictionaries: list[DictionaryOut] = Field(default_factory=list)
    web_click_select: bool = False
    web_reading_sparkles: bool = False
    web_reading_hover: bool = False
    web_click_underline: bool = False
    web_click_tts: bool = False
    web_popup_word_tts: bool = False
    web_study_words_after_paragraph: bool = False
    web_russian_dialogues: bool = False
    web_sparkle_count: int = 2
    web_sparkle_interval: float = 5.0
    web_sparkle_duration: float = 1.6
    web_sparkle_brightness: int = 100
    web_hover_duration: float = 0.45
    web_hover_brightness: int = 100
    translation_model: Optional[str] = None
    web_morphology_input_mode: Optional[str] = None
    log_tile_clicks: bool = False
    log_search_queries: bool = False
    default_model: Optional[str] = None
    default_display: str = "emoji"
    models: list[str] = Field(default_factory=list)
    displays: list[StructureDisplayOut] = Field(default_factory=list)


class StructurePreviewIn(BaseModel):
    text: str
    model: Optional[str] = None


class TelegramStructuresIn(BaseModel):
    telegram_user_id: int
    model: Optional[str] = None


class TelegramStructuresOut(BaseModel):
    model: str
    display: str
    analysis: str = "off"
    chunks: bool = False
    structures: dict[int, dict] = Field(default_factory=dict)


class TelegramTranslateIn(BaseModel):
    telegram_user_id: int


class TelegramTranslationsOut(BaseModel):
    translations: dict[int, str] = Field(default_factory=dict)


class TelegramSentenceAudioIn(BaseModel):
    telegram_user_id: int
    sentence_id: int
    lang: str = "en"


class TelegramSentenceExplainIn(BaseModel):
    telegram_user_id: int
    sentence_id: int


class TelegramExplanationOut(BaseModel):
    explanation: str


class TelegramPositionIn(BaseModel):
    telegram_user_id: int
    book_id: int
    paragraph: int


# ----- Тренировка по морфологии -----
class MorphologyMorpheme(BaseModel):
    text: str
    type: str


class MorphologyTaskIn(BaseModel):
    exclude_words: list[str] = Field(default_factory=list)


class MorphologyCheckIn(BaseModel):
    word: str
    morphemes: list[MorphologyMorpheme] = Field(default_factory=list)


class MorphologyCheckOut(BaseModel):
    word: str
    correct_morphemes: list[MorphologyMorpheme] = Field(default_factory=list)
    percent: int
    grade: int
    feedback: Optional[str] = None


# ----- Журналы активности (плитки и поиск) -----
class TileClickLogIn(BaseModel):
    tile_id: Optional[int] = None
    tile_name: Optional[str] = None
    url: str


class SearchQueryLogIn(BaseModel):
    engine: str
    query: str


# ----- Пользовательские файлы и папки -----
class FileFolderIn(BaseModel):
    name: str
    parent_id: Optional[int] = None


class UserFileItemOut(BaseModel):
    id: int
    name: str
    is_folder: bool
    parent_id: Optional[int] = None
    size: Optional[int] = None
    mime_type: Optional[str] = None
    created_at: Optional[datetime] = None


class UserFilesOut(BaseModel):
    folder_id: Optional[int] = None
    breadcrumbs: list[UserFileItemOut] = Field(default_factory=list)
    items: list[UserFileItemOut] = Field(default_factory=list)
