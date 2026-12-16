from datetime import datetime, timedelta

from sqlalchemy import delete, desc, insert, select, func, update
from sqlalchemy.orm import noload
from sqlalchemy.ext.asyncio import AsyncSession
from db import models, users, dto


async def Get_Max_Paragraph_Number_By_Book(
    db: AsyncSession, user_name: str, id_book: int
):
    user_id = await users.aget_user_id(db, user_name)
    res = await db.execute(
        select(models.Sentence.id_paragraph)
        .join(models.Book, models.Sentence.id_book == models.Book.id_book)
        .where(models.Book.user_id == user_id)
        .where(models.Book.id_book == id_book)
        .order_by(desc(models.Sentence.id_paragraph))
        .limit(1)
    )
    row = res.first()
    return row[0] if row else None


async def Get_Min_Paragraph_Number_By_Book(
    db: AsyncSession, user_name: str, id_book: int
):
    user_id = await users.aget_user_id(db, user_name)
    res = await db.execute(
        select(models.Sentence.id_paragraph)
        .join(models.Book, models.Sentence.id_book == models.Book.id_book)
        .where(models.Book.user_id == user_id)
        .where(models.Book.id_book == id_book)
        .order_by(models.Sentence.id_paragraph)
        .limit(1)
    )
    row = res.first()
    return row[0] if row else None


async def create_book(
    db: AsyncSession,
    user_name: str,
    book_name: str,
    paragraphs: list[list[str]],
) -> models.Book:
    """Создаёт книгу и её предложения одной транзакцией."""
    title = (book_name or "").strip()
    if not title:
        raise ValueError("Не указано название книги")

    rows: list[dict] = []
    for paragraph_index, sentences in enumerate(paragraphs, start=1):
        for sentence in sentences:
            text = sentence.strip()
            if text:
                rows.append(
                    {
                        "sentence": text,
                        "id_paragraph": paragraph_index,
                    }
                )
    if not rows:
        raise ValueError("Книга не содержит текста")

    user_id = await users.aget_user_id(db, user_name)
    if user_id is None:
        raise ValueError("Пользователь не найден")

    now = datetime.utcnow()
    book = models.Book(
        book_name=title,
        current_paragraph=1,
        user_id=user_id,
        dt=now,
        created_at=now,
    )
    db.add(book)
    await db.flush()

    for row in rows:
        row["id_book"] = book.id_book
    for start in range(0, len(rows), 1000):
        await db.execute(insert(models.Sentence), rows[start : start + 1000])
    return book


async def delete_book(db: AsyncSession, user_name: str, id_book: int) -> bool:
    """Удаляет книгу пользователя вместе с предложениями и кэшами."""
    user_id = await users.aget_user_id(db, user_name)
    if user_id is None:
        return False

    owner = (
        await db.execute(
            select(models.Book.id_book).where(
                models.Book.id_book == id_book,
                models.Book.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if owner is None:
        return False

    sentence_ids = select(models.Sentence.id_sentence).where(
        models.Sentence.id_book == id_book
    )
    await db.execute(
        delete(models.SentenceTranslation).where(
            models.SentenceTranslation.sentence_id.in_(sentence_ids)
        )
    )
    await db.execute(
        delete(models.SentenceExplanation).where(
            models.SentenceExplanation.sentence_id.in_(sentence_ids)
        )
    )
    await db.execute(
        delete(models.SentenceAudio).where(
            models.SentenceAudio.sentence_id.in_(sentence_ids)
        )
    )
    await db.execute(
        delete(models.PhraseTranslation).where(
            models.PhraseTranslation.sentence_id.in_(sentence_ids)
        )
    )
    await db.execute(
        delete(models.ReadingJournal).where(
            models.ReadingJournal.id_book == id_book
        )
    )
    await db.execute(
        delete(models.Sentence).where(models.Sentence.id_book == id_book)
    )
    await db.execute(
        delete(models.Book).where(
            models.Book.id_book == id_book,
            models.Book.user_id == user_id,
        )
    )
    return True


def _paragraph_progress(paragraph, min_paragraph, max_paragraph) -> float:
    if paragraph is None or min_paragraph is None or max_paragraph is None:
        return 0.0
    span = max_paragraph - min_paragraph + 1
    if span <= 0:
        return 0.0
    clamped = min(max(paragraph, min_paragraph), max_paragraph)
    return round((clamped - min_paragraph + 1) * 100.0 / span, 2)


async def get_book_details(
    db: AsyncSession, user_name: str, id_book: int
) -> dto.BookDetailsOut | None:
    """Подробности книги, прогресс и история прогресса по датам."""
    user_id = await users.aget_user_id(db, user_name)
    if user_id is None:
        return None

    book = (
        await db.execute(
            select(models.Book).where(
                models.Book.id_book == id_book,
                models.Book.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if book is None:
        return None

    stats = (
        await db.execute(
            select(
                func.count(models.Sentence.id_sentence),
                func.count(func.distinct(models.Sentence.id_paragraph)),
                func.min(models.Sentence.id_paragraph),
                func.max(models.Sentence.id_paragraph),
            ).where(models.Sentence.id_book == id_book)
        )
    ).one()
    sentence_count, total_paragraphs, min_p, max_p = stats

    with_stats = await get_user_books_with_stats(db, user_name)
    stats_book = next(
        (item for item in with_stats if item.id_book == id_book), None
    )
    paragraphs_read_24h = stats_book.paragraphs_read_24h if stats_book else 0

    events = (
        await db.execute(
            select(
                models.ReadingJournal.id_paragraph,
                models.ReadingJournal.dt,
            )
            .where(
                models.ReadingJournal.user_id == user_id,
                models.ReadingJournal.id_book == id_book,
            )
            .order_by(
                models.ReadingJournal.dt.asc(),
                models.ReadingJournal.row_id.asc(),
            )
        )
    ).all()

    daily_max: dict = {}
    for paragraph, event_dt in events:
        if paragraph is None or event_dt is None:
            continue
        day = event_dt.date()
        if day not in daily_max or paragraph > daily_max[day]:
            daily_max[day] = paragraph

    today = datetime.utcnow().date()
    start_day = min(daily_max) if daily_max else today
    end_day = max(today, start_day)
    progress_points: list[dto.BookProgressPoint] = []
    max_seen = None
    current_day = start_day
    while current_day <= end_day:
        if current_day in daily_max:
            if max_seen is None or daily_max[current_day] > max_seen:
                max_seen = daily_max[current_day]
        if max_seen is None:
            progress_points.append(
                dto.BookProgressPoint(
                    date=current_day.isoformat(),
                    paragraph=book.current_paragraph,
                    progress_percent=_paragraph_progress(
                        book.current_paragraph, min_p, max_p
                    ),
                )
            )
        else:
            progress_points.append(
                dto.BookProgressPoint(
                    date=current_day.isoformat(),
                    paragraph=max_seen,
                    progress_percent=_paragraph_progress(
                        max_seen, min_p, max_p
                    ),
                )
            )
        current_day += timedelta(days=1)

    return dto.BookDetailsOut(
        id_book=book.id_book,
        book_name=book.book_name,
        created_at=book.created_at,
        last_read_at=book.dt,
        current_paragraph=book.current_paragraph,
        min_paragraph=min_p,
        max_paragraph=max_p,
        total_paragraphs=int(total_paragraphs or 0),
        sentence_count=int(sentence_count or 0),
        progress_percent=_paragraph_progress(
            book.current_paragraph, min_p, max_p
        ),
        paragraphs_read_24h=int(paragraphs_read_24h or 0),
        progress_by_date=progress_points,
    )


async def rename_book(
    db: AsyncSession, user_name: str, id_book: int, new_name: str
) -> models.Book | None:
    title = (new_name or "").strip()
    if not title:
        raise ValueError("Не указано название книги")
    user_id = await users.aget_user_id(db, user_name)
    if user_id is None:
        return None
    book = (
        await db.execute(
            select(models.Book).where(
                models.Book.id_book == id_book,
                models.Book.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if book is None:
        return None
    book.book_name = title
    await db.flush()
    return book


async def reset_book_progress(
    db: AsyncSession, user_name: str, id_book: int
) -> bool:
    user_id = await users.aget_user_id(db, user_name)
    if user_id is None:
        return False
    book = (
        await db.execute(
            select(models.Book).where(
                models.Book.id_book == id_book,
                models.Book.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if book is None:
        return False

    min_p = (
        await db.execute(
            select(func.min(models.Sentence.id_paragraph)).where(
                models.Sentence.id_book == id_book
            )
        )
    ).scalar_one_or_none()
    await db.execute(
        delete(models.ReadingJournal).where(
            models.ReadingJournal.user_id == user_id,
            models.ReadingJournal.id_book == id_book,
        )
    )
    book.current_paragraph = int(min_p) if min_p is not None else 1
    await db.flush()
    return True


async def get_user_books_with_stats(
    db: AsyncSession, user_name: str
) -> list[dto.BookWithStatsDTO]:
    from datetime import datetime, timedelta

    # Subquery to count paragraphs read in the last 24 hours for each book
    last_24h = datetime.utcnow() - timedelta(hours=24)
    paragraphs_last_24h = (
        select(
            models.ReadingJournal.id_book,
            (
                func.max(models.ReadingJournal.id_paragraph)
                - func.min(models.ReadingJournal.id_paragraph)
            ).label("paragraphs_read_24h"),
        )
        .join(models.User, models.ReadingJournal.user_id == models.User.user_id)
        .where(
            models.User.name == user_name, models.ReadingJournal.dt >= last_24h
        )
        .group_by(models.ReadingJournal.id_book)
        .subquery()
    )

    stmt = (
        select(
            models.Book,
            func.min(models.Sentence.id_paragraph).label("min_p"),
            func.max(models.Sentence.id_paragraph).label("max_p"),
            func.coalesce(paragraphs_last_24h.c.paragraphs_read_24h, 0).label(
                "paragraphs_read_24h"
            ),
        )
        .join(models.User, models.Book.user_id == models.User.user_id)
        .outerjoin(
            models.Sentence, models.Book.id_book == models.Sentence.id_book
        )
        .outerjoin(
            paragraphs_last_24h,
            models.Book.id_book == paragraphs_last_24h.c.id_book,
        )
        .where(models.User.name == user_name)
        .group_by(
            models.Book.id_book, paragraphs_last_24h.c.paragraphs_read_24h
        )
        .order_by(
            desc(models.Book.dt).nullslast(), models.Book.id_book
        )
    )

    results = (await db.execute(stmt)).all()

    books_processed = []
    for row in results:
        book = row[0]
        book.Min_Paragraph_Number = row.min_p
        book.Max_Paragraph_Number = row.max_p
        book.paragraphs_read_24h = row.paragraphs_read_24h or 0
        books_processed.append(book)

    return books_processed


async def get_paragraph(
    db: AsyncSession,
    id_book: int,
    id_paragraph: int,
    user_name: str,
):
    res = await db.execute(
        select(models.Sentence)
        .join(models.Book, models.Sentence.id_book == models.Book.id_book)
        .join(models.User, models.Book.user_id == models.User.user_id)
        .where(models.User.name == user_name)
        .where(models.Book.id_book == id_book)
        .where(models.Sentence.id_paragraph == id_paragraph)
        .order_by(models.Sentence.id_sentence)
    )
    return res.scalars().all()


async def get_sentence(
    db: AsyncSession, sentence_id: int, user_name: str
):
    """Возвращает предложение, только если книга принадлежит пользователю."""
    res = await db.execute(
        select(models.Sentence)
        .join(models.Book, models.Sentence.id_book == models.Book.id_book)
        .join(models.User, models.Book.user_id == models.User.user_id)
        .where(models.User.name == user_name)
        .where(models.Sentence.id_sentence == sentence_id)
    )
    return res.scalar_one_or_none()


async def save_book_position(
    db: AsyncSession,
    id_book: int,
    new_current_paragraph: int,
    user_name: str,
):
    min_p = await Get_Min_Paragraph_Number_By_Book(db, user_name, id_book)
    max_p = await Get_Max_Paragraph_Number_By_Book(db, user_name, id_book)
    if (
        min_p is not None
        and max_p is not None
        and (min_p <= new_current_paragraph <= max_p)
    ):
        await db.execute(
            update(models.Book)
            .where(models.Book.id_book == id_book)
            .values(
                current_paragraph=new_current_paragraph, dt=datetime.utcnow()
            )
        )
        user_id = await users.aget_user_id(db, user_name)
        await save_book_read_event(db, user_id, id_book, new_current_paragraph)


async def get_book(
    db: AsyncSession, id_book: int, user_name: str
) -> dto.BookWithStatsDTO:
    books_list = await get_user_books_with_stats(db, user_name)
    return next(filter(lambda x: x.id_book == id_book, books_list), None)


async def last_opened_book(db: AsyncSession, user_name: str):
    user_id = await users.aget_user_id(db, user_name)
    res = await db.execute(
        select(models.Book)
        .options(noload("*"))
        .where(models.Book.user_id == user_id)
        .order_by(desc(models.Book.dt))
        .limit(1)
    )
    return res.scalar_one_or_none()


async def save_book_read_event(
    db: AsyncSession, id_user, id_book, id_paragraph
):
    db.add(
        models.ReadingJournal(
            user_id=id_user,
            id_book=id_book,
            id_paragraph=id_paragraph,
            dt=datetime.utcnow(),
        )
    )
    await db.flush()
