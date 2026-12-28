from typing import Literal, Optional

from fastapi import FastAPI, Request, Form, Depends, HTTPException, Response
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import uuid
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from passlib.context import CryptContext
from sqlalchemy.orm import declarative_base
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.exc import OperationalError, DBAPIError

from db import syllables, books, phrases, models, dto, pages, telegram, users
from db import files as user_files
from db import activity as activity_log
from db import preferences as user_preferences
from db import dictionaries as dictionary_repo
from db import translations as sentence_cache
from db import usage as usage_log
from dialogue_typography import to_russian_dialogue
from pydantic import BaseModel
from urllib.parse import quote
from io import BytesIO
import gtts
import httpx
import json
import anyio
import logging
import re
import time

from db.dto import SyllablesInTextIn
from wooordhunt import parser
from settings import Settings
from translate import (
    MORPHEME_TYPES,
    TranslationError,
    check_morphology,
    explain_sentence,
    generate_morphology_word,
    translate_phrases,
    translate_sentences,
)
import structure as structure_service
from book_import import (
    BookImportError,
    MAX_BOOK_FILE_SIZE,
    parse_book,
)


settings = Settings()
log = logging.getLogger(__name__)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)
app.add_middleware(
    SessionMiddleware,
    secret_key="super-secret-key-change-in-production",
    session_cookie="session_cookie",
    https_only=True,
    same_site="none",
    max_age=86400 * 365,
)

pwd_context = CryptContext(schemes=["sha256_crypt"], deprecated="auto")

DATABASE_URL = (
    f"postgresql+asyncpg://{settings.DATABASE_USER}:"
    f"{settings.DATABASE_PASSWORD}@{settings.DATABASE_HOST}:"
    f"{settings.DATABASE_PORT}/{settings.DATABASE_NAME}"
)

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=50,
    max_overflow=100,
)
SessionLocal = async_sessionmaker(
    bind=engine,
    autoflush=True,
    expire_on_commit=False,
    class_=AsyncSession,
)
Base = declarative_base()


async def get_db() -> AsyncSession:
    async with SessionLocal() as session:
        yield session


async def get_db_autocommit() -> AsyncSession:
    """Сессия с автокоммитом для операций добавления/обновления"""
    db = SessionLocal()
    try:
        yield db
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    finally:
        await db.close()


# Глобальные обработчики ошибок БД, чтобы не отдавать 500 и стек-трейс клиенту
@app.exception_handler(OperationalError)
async def operational_error_handler(request: Request, exc: OperationalError):
    # При операционных ошибках (соединение разорвано и т.п.) сбрасываем пул
    try:
        engine.dispose()
    except Exception:
        # Игнорируем ошибки утилизации пула – это best-effort
        pass
    return JSONResponse(
        status_code=503,
        content={
            "detail": "База данных временно недоступна. Повторите попытку позднее.",
            "error": "operational_error",
        },
    )


@app.exception_handler(DBAPIError)
async def dbapi_error_handler(request: Request, exc: DBAPIError):
    # Если соединение признано недействительным – возвращаем 503
    if getattr(exc, "connection_invalidated", False):
        try:
            engine.dispose()
        except Exception:
            pass
        return JSONResponse(
            status_code=503,
            content={
                "detail": "База данных недоступна (потеряно соединение). Повторите попытку.",
                "error": "db_connection_invalidated",
            },
        )
    # Прочие ошибки DBAPI считаем ошибкой сервера
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Ошибка при обращении к базе данных.",
            "error": "db_error",
        },
    )


from sqlalchemy import func, select


async def get_current_user(
    request: Request, db: AsyncSession = Depends(get_db)
):
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    result = await db.execute(
        select(models.User).where(models.User.name == username)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="Пользователь не найден")
    return user


# --- API ---
@app.post("/api/set_password")
async def set_password(
    target_username: str = Form(...),
    new_password: str = Form(...),
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_autocommit),
):
    # ищем пользователя, чьё имя указано
    user = (
        await db.execute(
            select(models.User).where(models.User.name == target_username)
        )
    ).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    # разрешаем менять пароль только себе
    if current_user.name != target_username:
        raise HTTPException(
            status_code=403, detail="Можно менять только свой пароль"
        )

    # хешируем и обновляем
    user.hashed_password = pwd_context.hash(new_password)
    db.add(user)
    await db.commit()

    return {"message": "Пароль успешно обновлён"}


@app.post("/api/register")
async def register(
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db_autocommit),
):
    existing = (
        await db.execute(
            select(models.User).where(models.User.name == username)
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=400, detail="Пользователь уже существует"
        )
    hashed_password = pwd_context.hash(password)
    new_user = models.User(
        name=username,
        uuid=str(uuid.uuid4()),
        hashed_password=hashed_password,
    )
    db.add(new_user)
    await db.commit()
    return {"message": "Регистрация успешна"}


@app.post("/api/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    user = (
        await db.execute(
            select(models.User).where(models.User.name == username)
        )
    ).scalar_one_or_none()
    if not user or not pwd_context.verify(password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Неверные данные")
    request.session["user"] = user.name
    return {
        "message": "Вход выполнен",
        "user": user.name,
        "is_admin": user.name == "admin",
    }


@app.post("/api/logout")
async def logout(request: Request):
    request.session.clear()
    return {"message": "Выход выполнен"}


@app.get("/api/secret")
async def secret(user: models.User = Depends(get_current_user)):
    return {"message": f"Секретная страница, {user.name}!"}


# --- Доп.эндпоинт для проверки сессии ---
@app.get("/api/me")
async def me(request: Request, db: AsyncSession = Depends(get_db)):
    username = request.session.get("user")
    if not username:
        return {"authenticated": False}
    user = (
        await db.execute(
            select(models.User).where(models.User.name == username)
        )
    ).scalar_one_or_none()
    if not user:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "user": user.name,
        "email": "emty@email.dummy",
        "is_admin": user.name == "admin",
    }


@app.get("/api/phrases", response_model=list[dto.Phrase])
async def phrases_list(
    request: Request,
    ready: Literal["0", "1"] = "0",
    db: AsyncSession = Depends(get_db),
):
    return await phrases.get_phrases_by_user(
        db, request.session.get("user"), int(ready)
    )


@app.get("/api/phrase", response_model=dto.Phrase)
async def get_phrase_by_id(
    request: Request, id_phrase: int, db: AsyncSession = Depends(get_db)
):
    if request.session.get("user"):
        return await phrases.get_phrase_by_id(
            db, id_phrase, request.session.get("user")
        )
    else:
        raise HTTPException(status_code=401, detail="Требуется авторизация")


@app.post("/api/phrase/status")
async def set_phrase_status(
    request: Request,
    id_phrase: int,
    status: Literal["0", "1"],
    db: AsyncSession = Depends(get_db_autocommit),
):
    if request.session.get("user"):
        await phrases.set_phrase_status(
            db, id_phrase, int(status), request.session.get("user")
        )
    else:
        raise HTTPException(status_code=401, detail="Требуется авторизация")


@app.get("/api/phrase/next", response_model=dto.Phrase)
async def get_next_phrase(
    request: Request,
    current_phrase_id: int,
    db: AsyncSession = Depends(get_db_autocommit),
):
    if request.session.get("user"):
        return await phrases.get_next_phrase(
            db, current_phrase_id, request.session.get("user")
        )
    else:
        raise HTTPException(status_code=401, detail="Требуется авторизация")


@app.post("/api/phrase", response_model=dto.Phrase)
async def phrase(
    request: Request,
    phrase: dto.Phrase,
    db: AsyncSession = Depends(get_db_autocommit),
):
    if request.session.get("user"):
        return await phrases.save_phrase(
            db, phrase, request.session.get("user")
        )
    else:
        raise HTTPException(status_code=401, detail="Требуется авторизация")


@app.get("/api/phrase/repeated_today", response_model=dto.RepeatedToday)
async def get_phrases_repeated_today(
    request: Request, db: AsyncSession = Depends(get_db)
):
    if request.session.get("user"):
        count = await phrases.get_phrases_count_repeated_today(
            db, request.session.get("user")
        )
        return dto.RepeatedToday(count=count)
    else:
        raise HTTPException(status_code=401, detail="Требуется авторизация")


@app.get("/api/syllable", response_model=dto.Syllable)
async def get_syllable(
    request: Request,
    syllable_id: int = None,
    db: AsyncSession = Depends(get_db),
):
    return await syllables.get_syllable(
        db, syllable_id, request.session.get("user")
    )


@app.post("/api/syllable", response_model=dto.Syllable)
async def save_syllable(
    request: Request,
    syllable_dto: dto.Syllable,
    db: AsyncSession = Depends(get_db_autocommit),
):
    return await syllables.save_syllable(
        db, syllable_dto, request.session.get("user")
    )


@app.get("/api/syllable/next", response_model=Optional[dto.Syllable])
async def get_next_syllable(
    request: Request,
    current_syllable_id: int,
    db: AsyncSession = Depends(get_db_autocommit),
):
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Not authenticated")

    return await syllables.get_next_syllable(db, current_syllable_id, username)


@app.get("/api/syllables/search", response_model=list[dto.Syllable])
async def get_syllables_by_word_part_endpoint(
    request: Request,
    response: Response,
    ready: Literal["0", "1"] = "0",
    word_part: str = "",
    offset: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    """Возвращает список слогов по подстроке слова и признаку готовности.

    Параметры:
    - ready: "0" или "1" — фильтр выученности
    - word_part: подстрока для поиска в поле word
    - offset, limit: пагинация
    """
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")

    total = await syllables.count_syllables_by_word_part(
        db=db,
        user_name=username,
        ready=int(ready),
        word_part=word_part,
    )
    response.headers["X-Total-Count"] = str(total)
    return await syllables.get_syllables_by_word_part(
        db=db,
        user_name=username,
        ready=int(ready),
        word_part=word_part,
        offset=offset,
        limit=limit,
    )


@app.get("/api/syllable/repeated_today", response_model=dto.RepeatedToday)
async def get_syllables_repeated_today(
    request: Request, db: AsyncSession = Depends(get_db)
):
    if request.session.get("user"):
        count = await syllables.get_syllables_count_repeated_today(
            db, request.session.get("user")
        )
        return dto.RepeatedToday(count=count)
    else:
        raise HTTPException(status_code=401, detail="Требуется авторизация")


@app.get("/api/books", response_model=list[dto.BookWithStatsDTO])
async def get_books(request: Request, db: AsyncSession = Depends(get_db)):
    return await books.get_user_books_with_stats(
        db, request.session.get("user")
    )


async def _create_book_from_upload(
    form, user_name: str, db: AsyncSession
) -> dto.BookImportOut:
    file = form.get("file")
    if file is None or not hasattr(file, "read"):
        raise HTTPException(status_code=400, detail="Файл книги не передан")

    filename = getattr(file, "filename", None) or "book.txt"
    data = await file.read()
    if len(data) > MAX_BOOK_FILE_SIZE:
        max_mb = MAX_BOOK_FILE_SIZE // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"Файл слишком большой (максимум {max_mb} МБ)",
        )

    raw_name = form.get("book_name")
    book_name = str(raw_name).strip() if raw_name else ""
    try:
        parsed = parse_book(data, filename, title_override=book_name or None)
        book = await books.create_book(
            db, user_name, parsed.title, parsed.paragraphs
        )
    except (BookImportError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return dto.BookImportOut(
        id_book=book.id_book,
        book_name=book.book_name,
        paragraphs=len(parsed.paragraphs),
        sentences=parsed.sentence_count,
    )


@app.post("/api/books/import", response_model=dto.BookImportOut)
async def import_book(
    request: Request,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Загружает книгу из TXT/FB2/EPUB для текущего пользователя."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    form = await request.form()
    return await _create_book_from_upload(form, user_name, db)


@app.delete("/api/books/{book_id}")
async def delete_book_endpoint(
    request: Request,
    book_id: int,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Удаляет книгу текущего пользователя."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    deleted = await books.delete_book(db, user_name, book_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Book not found")
    return {"status": "ok"}


@app.get("/api/books/{book_id}", response_model=dto.BookDetailsOut)
async def get_book_details_endpoint(
    request: Request,
    book_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Детали книги, прогресс и график прогресса по датам."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    details = await books.get_book_details(db, user_name, book_id)
    if details is None:
        raise HTTPException(status_code=404, detail="Book not found")
    return details


@app.patch("/api/books/{book_id}", response_model=dto.BookRenameOut)
async def rename_book_endpoint(
    request: Request,
    book_id: int,
    payload: dto.BookRenameIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Переименовывает книгу пользователя."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    try:
        book = await books.rename_book(
            db, user_name, book_id, payload.book_name
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    return dto.BookRenameOut(id_book=book.id_book, book_name=book.book_name)


@app.post("/api/books/{book_id}/reset-progress")
async def reset_book_progress_endpoint(
    request: Request,
    book_id: int,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Сбрасывает прогресс чтения и историю чтения книги."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    reset = await books.reset_book_progress(db, user_name, book_id)
    if not reset:
        raise HTTPException(status_code=404, detail="Book not found")
    return {"status": "ok"}


@app.get("/api/book", response_model=dto.BookWithStatsDTO)
async def get_book_information(
    request: Request, book_id: int, db: AsyncSession = Depends(get_db)
):
    if not request.session.get("user"):
        raise HTTPException(status_code=401, detail="User not authenticated")

    book = await books.get_book(db, book_id, request.session.get("user"))

    if book is None:
        raise HTTPException(status_code=404, detail="Book not found.")

    return book


@app.get("/api/book/last", response_model=dto.BookDTO)
async def get_last_opened_book(
    request: Request, db: AsyncSession = Depends(get_db)
):
    if not request.session.get("user"):
        raise HTTPException(status_code=401, detail="User not authenticated")

    return await books.last_opened_book(db, request.session.get("user"))


@app.get("/api/book/paragraph", response_model=list[dto.SentenceDTO])
async def get_book_paragraph(
    request: Request,
    id_book: int,
    id_paragraph: int,
    db: AsyncSession = Depends(get_db),
):
    user_name = request.session.get("user")
    sentences = await books.get_paragraph(
        db,
        id_book=id_book,
        id_paragraph=id_paragraph,
        user_name=user_name,
    )
    if not user_name:
        return sentences
    user_id = await users.aget_user_id(db, user_name)
    if user_id is None:
        return sentences
    prefs = await user_preferences.get_preferences(db, user_id)
    if not prefs.web_russian_dialogues:
        return sentences
    return [
        dto.SentenceDTO(
            id_sentence=sentence.id_sentence,
            sentence=to_russian_dialogue(sentence.sentence),
            id_book=sentence.id_book,
            id_paragraph=sentence.id_paragraph,
        )
        for sentence in sentences
    ]


@app.post("/api/book/paragraph")
async def save_book_position(
    request: Request,
    data: dto.BookPositionIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    await books.save_book_position(
        db,
        id_book=data.id_book,
        new_current_paragraph=data.id_new_paragraph,
        user_name=request.session.get("user"),
    )


class TTSIn(BaseModel):
    text: str
    lang: Optional[str] = "en"


@app.post("/api/text_to_speech")
async def text_to_speech(request: Request, payload: TTSIn):
    if not request.session.get("user"):
        raise HTTPException(status_code=401, detail="User not authenticated")

    text = (payload.text or "").strip()

    if not text:
        raise HTTPException(status_code=400, detail="Text is empty")

    try:

        def _make_tts():
            tts = gtts.gTTS(text=text, lang=payload.lang or "en")
            buf = BytesIO()
            tts.write_to_fp(buf)
            buf.seek(0)
            return buf

        buf = await anyio.to_thread.run_sync(_make_tts)
        return StreamingResponse(buf, media_type="audio/mpeg")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS error: {e}")


class LLMAnalyzeIn(BaseModel):
    text: str


from mistralai import Mistral


@app.post("/api/llm/analyze")
async def analyze_text_with_llm(payload: LLMAnalyzeIn):
    """
    Принимает текст, отправляет запрос в локальный Ollama (как в exp.py),
    и возвращает JSON-результат анализа.
    """
    with Mistral(
        api_key="7KzulYHjsyUpnBJPn5sUQDZYEB7V4maR",
    ) as mistral:
        text = (payload.text or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Text is empty")

        try:
            res = mistral.chat.complete(
                model="mistral-small-latest",
                messages=[
                    {
                        "content": f"""
                        Проанализируй английский текст: "{text}"
                        Верни строго JSON на русском языке со следующей структурой:
                        {{
                            "translation": "перевод на русский",
                            "grammar": "разбор грамматики исходной фразы на русском языке",
                            "idioms": ["список идиом с их переводом на русский язык"],
                            "cultural_references": "культурные отсылки на русском языке"
                        }}
                        """,
                        "role": "user",
                    },
                ],
                stream=False,
                response_format={"type": "json_object"},
            )
        except httpx.ConnectError:
            raise HTTPException(
                status_code=503,
                detail="LLM недоступен: ошибка сетевого подключения (DNS/интернет). Повторите позже.",
            )
        except httpx.TimeoutException:
            raise HTTPException(
                status_code=504, detail="LLM не ответил вовремя"
            )
        except Exception as e:
            raise HTTPException(
                status_code=502, detail=f"LLM upstream error: {e}"
            )

        # Попытка извлечь текст ответа и вернуть его как JSON
        try:
            # Новые версии SDK могут иметь удобное поле output_text
            output_text = getattr(res, "output_text", None)

            if not output_text:
                # Универсальное извлечение из первой choice
                msg = res.choices[0].message
                content = getattr(msg, "content", "")
                if isinstance(content, list):
                    # content может быть списком частей с полем text
                    parts = []
                    for part in content:
                        text_part = getattr(part, "text", None)
                        if text_part:
                            parts.append(text_part)
                    output_text = "".join(parts)
                else:
                    output_text = content

            # Преобразуем в dict и возвращаем
            import json as _json

            return _json.loads(output_text)
        except Exception as e:
            # Если не удалось распарсить, вернем как 500 с текстом ошибки
            raise HTTPException(status_code=500, detail=f"LLM parse error: {e}")


@app.post("/api/llm/analyze_local_ollama")
async def analyze_text_with_llm_local_ollama(payload: LLMAnalyzeIn):
    """
    Принимает текст, отправляет запрос в локальный Ollama (как в exp.py),
    и возвращает JSON-результат анализа.
    """
    text = (payload.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text is empty")

    # Если запускаешь Python ВНУТРИ докера, замени 127.0.0.1 на 'ollama'
    # Здесь используем тот же URL, что и в exp.py
    url = "http://192.168.0.19:11434/api/generate"

    prompt = f"""
    Проанализируй английский текст: "{text}"
    Верни строго JSON на русском языке со следующей структурой:
    {{
        "translation": "перевод на русский",
        "grammar": "разбор грамматики исходной фразы на русском языке",
        "idioms": [
                    {
        "idiom":"идеома из предложеного предложения",
                        "translation":"перевод и объяснение идиомы на русском языке"
                    },
        ],
        "cultural_references": "культурные отсылки на русском языке"
    }}
    """

    payload_req = {
        "model": "llama3.2",
        "prompt": prompt,
        "stream": False,
        "format": "json",
    }

    try:
        async with httpx.AsyncClient(timeout=400) as client:
            resp = await client.post(url, json=payload_req)
            resp.raise_for_status()
            data = resp.json()
            # Ollama возвращает JSON-строку в поле 'response'
            return json.loads(data.get("response", "{}"))
    except httpx.ConnectError:
        raise HTTPException(
            status_code=502,
            detail="Не удалось подключиться к Ollama. Проверь, запущен ли контейнер.",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLM error: {e}")


@app.post("/api/syllables/in_text", response_model=list[dto.Syllable])
async def get_user_syllables_in_text_endpoint(
    request: Request,
    payload: SyllablesInTextIn,
    db: AsyncSession = Depends(get_db),
):
    """
    Возвращает слоги пользователя (ready == 0), встречающиеся в переданном тексте.
    Текст передаётся в теле запроса: {"text": "..."}
    Требуется авторизация по сессии.
    """
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")

    if payload.text is None:
        raise HTTPException(status_code=400, detail="Text is empty")

    text = (payload.text or "").strip()

    if not text:
        return []

    return await syllables.get_user_syllables_in_text(
        db=db, text=text, username=username
    )


@app.get("/api/dictionary/lookup", response_model=dto.DictionaryLookupOut)
async def dictionary_lookup(
    word: str,
    dictionary: Optional[str] = None,
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Ищет словарную статью в импортированном словаре."""
    dictionaries = await dictionary_repo.list_dictionaries(db)
    if dictionary is not None:
        selected = next(
            (item for item in dictionaries if item.slug == dictionary),
            None,
        )
        if selected is None:
            raise HTTPException(status_code=404, detail="Dictionary not found")
    else:
        prefs = await user_preferences.get_preferences(
            db, current_user.user_id
        )
        selected = dictionary_repo.resolve_dictionary(
            prefs.web_dictionary, dictionaries
        )
    if selected is None:
        raise HTTPException(
            status_code=404, detail="Dictionary is not selected"
        )
    return await dictionary_repo.lookup_word(db, selected, word)


@app.post("/api/dictionary/add-syllable", response_model=dto.Syllable)
async def dictionary_add_syllable(
    payload: dto.DictionaryAddSyllableIn,
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Создаёт слово на запоминании из словарной статьи."""
    dictionaries = await dictionary_repo.list_dictionaries(db)
    if payload.dictionary:
        selected = next(
            (
                item
                for item in dictionaries
                if item.slug == payload.dictionary
            ),
            None,
        )
        if selected is None:
            raise HTTPException(status_code=404, detail="Dictionary not found")
    else:
        prefs = await user_preferences.get_preferences(
            db, current_user.user_id
        )
        selected = dictionary_repo.resolve_dictionary(
            prefs.web_dictionary, dictionaries
        )
    if selected is None:
        raise HTTPException(
            status_code=400, detail="Dictionary is not selected"
        )

    lookup = await dictionary_repo.lookup_word(db, selected, payload.word)
    if not lookup.entries:
        raise HTTPException(
            status_code=404, detail="No dictionary entry for this word"
        )

    syllable_data = dictionary_repo.lookup_to_syllable(lookup, payload.word)
    existing = await syllables.get_syllable_by_word(db, syllable_data.word)
    if existing is not None:
        if existing.user_id == current_user.user_id:
            return existing
        raise HTTPException(
            status_code=409,
            detail="Слово уже добавлено другим пользователем",
        )
    return await syllables.save_syllable(
        db, syllable_data, current_user.name
    )


@app.get("/api/word_from_wooordhunt", response_model=dto.Syllable)
async def word_from_wooordhunt(request: Request, word: str) -> dto.Syllable:
    lc_link = rf"https://wooordhunt.ru/word/{word}"
    wh = await anyio.to_thread.run_sync(parser.Wooordhunt, lc_link)

    # Собираем данные не из БД, но приводим их к DTO, совместимому с моделью Syllable
    examples_list = await anyio.to_thread.run_sync(wh.get_examples) or []
    # Сконвертируем список примеров в строку для поля examples (Pydantic ожидает str)
    examples_text = (
        "\n".join(
            f"{item.get('example', '').strip()} — {item.get('translate', '') or ''}"
            for item in examples_list
        )
        or None
    )

    # И одновременно подготовим paragraphs как структурированный список
    paragraphs = [
        dto.SyllableParagraph(
            example=item.get("example"),
            translate=item.get("translate"),
            sequence=idx + 1,
        )
        for idx, item in enumerate(examples_list)
    ]

    syllable_dto = dto.Syllable(
        syllable_id=None,
        word=word,
        transcription=await anyio.to_thread.run_sync(wh.get_transcription),
        translations=await anyio.to_thread.run_sync(wh.get_translation),
        examples=examples_text,
        show_count=0,
        ready=0,
        last_view=None,
        user_id=None,
        paragraphs=paragraphs,
    )

    return syllable_dto


@app.get("/api/start_page")
async def start_page(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Возвращает данные для построения структуры стартовой страницы пользователя
    """

    return await pages.get_start_page(
        db=db, user_name=request.session.get("user")
    )


@app.get("/api/tile_icon")
async def tile_icon(
    request: Request, file_name: str, db: AsyncSession = Depends(get_db)
) -> Response:
    content, content_type, created_at = await pages.get_icon(
        db=db, file_name=file_name
    )
    """
    Возвращает иконку для плитки по имени её файла
    """

    if not content:
        raise HTTPException(status_code=404, detail="Icon not found")

    # Build strong ETag from content bytes
    etag = 'W/"' + hashlib.sha256(content).hexdigest() + '"'

    # Handle conditional request via If-None-Match
    inm = request.headers.get("if-none-match")
    if inm and inm == etag:
        # Not modified, no body
        return Response(
            status_code=304,
            headers={
                "ETag": etag,
                "Cache-Control": "public, max-age=86400",
            },
        )

    headers = {
        "ETag": etag,
        "Cache-Control": "public, max-age=86400",
    }

    # Optionally include Last-Modified if available
    if created_at and isinstance(created_at, datetime):
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        headers["Last-Modified"] = created_at.strftime(
            "%a, %d %b %Y %H:%M:%S GMT"
        )

    # Fallback conditional with If-Modified-Since
    ims = request.headers.get("if-modified-since")
    if ims and "Last-Modified" in headers:
        try:
            # Compare parsed dates to decide 304
            from email.utils import parsedate_to_datetime

            ims_dt = parsedate_to_datetime(ims)
            lm_dt = parsedate_to_datetime(headers["Last-Modified"])
            if lm_dt <= ims_dt:
                return Response(
                    status_code=304,
                    headers={
                        "ETag": etag,
                        "Cache-Control": headers["Cache-Control"],
                        "Last-Modified": headers["Last-Modified"],
                    },
                )
        except Exception:
            pass

    return Response(content=content, media_type=content_type, headers=headers)


# ----- Tiles CRUD -----
@app.post("/api/tiles", response_model=dto.TileDTO)
async def create_tile_endpoint(
    request: Request,
    payload: dto.TileCreateIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    try:
        tile = await pages.create_tile(
            db,
            username,
            row_id=payload.row_id,
            tile_index=payload.tile_index,
            name=payload.name,
            hyperlink=payload.hyperlink,
            onclick=payload.onclick,
            icon=payload.icon,
            color=payload.color,
        )
        return dto.TileDTO.model_validate(tile)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.put("/api/tiles", response_model=dto.TileDTO)
async def update_tile_endpoint(
    request: Request,
    payload: dto.TileUpdateIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    try:
        tile = await pages.update_tile(
            db,
            username,
            tile_id=payload.tile_id,
            name=payload.name,
            hyperlink=payload.hyperlink,
            onclick=payload.onclick,
            icon=payload.icon,
            color=payload.color,
        )
        return dto.TileDTO.model_validate(tile)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/tiles/{tile_id}")
async def delete_tile_endpoint(
    request: Request,
    tile_id: int,
    db: AsyncSession = Depends(get_db_autocommit),
):
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    try:
        await pages.delete_tile(db, username, tile_id=tile_id)
        return {"status": "ok"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ----- Rows management -----
class RowCreateIn(BaseModel):
    row_name: str
    row_type: Optional[int] = 0
    row_index: Optional[int] = 0
    page_id: Optional[int] = 1


@app.post("/api/rows")
async def create_row_endpoint(
    request: Request,
    payload: RowCreateIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    try:
        row = await pages.create_row(
            db,
            username,
            row_name=payload.row_name,
            row_type=payload.row_type or 0,
            row_index=payload.row_index or 0,
            page_id=payload.page_id or 1,
        )
        return {
            "row_id": row.row_id,
            "row_name": row.row_name,
            "row_type": row.row_type,
            "row_index": row.row_index,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/rows/{row_id}")
async def delete_row_endpoint(
    request: Request,
    row_id: int,
    db: AsyncSession = Depends(get_db_autocommit),
):
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    try:
        await pages.delete_row(db, username, row_id=row_id)
        return {"status": "ok"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ----- Icon upload -----
@app.post("/api/icons/upload")
async def upload_icon(
    request: Request,
    db: AsyncSession = Depends(get_db_autocommit),
):
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    form = await request.form()
    file = form.get("file")
    if not file:
        raise HTTPException(status_code=400, detail="file is required")
    filename = (
        form.get("filename") or getattr(file, "filename", None) or "icon.bin"
    )
    content_type = (
        getattr(file, "content_type", None) or "application/octet-stream"
    )
    data = await file.read()
    await pages.save_icon(
        db, filename=filename, content_type=content_type, data=data
    )
    return {"status": "ok", "filename": filename}


@app.post("/api/tiles/order")
async def set_tile_order_endpoint(
    request: Request,
    payload: dto.RowTileOrderIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    try:
        await pages.set_row_tile_index(
            db,
            username,
            row_id=payload.row_id,
            tile_id=payload.tile_id,
            tile_index=payload.tile_index,
        )
        return {"status": "ok"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/syllables/learned")
async def set_syllable_as_learned(
    request: Request,
    payload: dto.SyllableId,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Помечает слово как изученное"""
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")

    await syllables.set_syllable_as_learned(
        db=db,
        username=username,
        syllable_id=payload.syllable_id,
    )

    return {"status": "ok"}


@app.post("/api/syllables/unlearned")
async def set_syllable_as_unlearned(
    request: Request,
    payload: dto.SyllableId,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Помечает слово как не изученное"""
    username = request.session.get("user")
    if not username:
        raise HTTPException(status_code=401, detail="Требуется авторизация")

    await syllables.set_syllable_as_unlearned(
        db=db,
        username=username,
        syllable_id=payload.syllable_id,
    )

    return {"status": "ok"}


# ----- Telegram integration -----
_TOKEN_RE = re.compile(r"\b[\w'-]+\b", re.UNICODE)


def _study_words_per_sentence(
    sentences: list[models.Sentence],
    study_words: list[models.Syllable],
) -> list[list[dto.TelegramStudyWord]]:
    """Раздаёт слова на изучении по предложениям (с дублями)."""
    by_sentence: list[list[dto.TelegramStudyWord]] = []
    for sentence in sentences:
        tokens = {token.lower() for token in _TOKEN_RE.findall(sentence.sentence)}
        match = [
            dto.TelegramStudyWord(
                word=word.word or "",
                transcription=word.transcription,
                translations=word.translations,
            )
            for word in study_words
            if (word.word or "").lower() in tokens
        ]
        by_sentence.append(match)
    return by_sentence


DEFAULT_STRUCTURE_DISPLAY = "emoji"


def _resolve_structure_model(requested: Optional[str]) -> Optional[str]:
    models = structure_service.available_models()
    if not models:
        return None
    if requested in models:
        return requested
    return models[0]


def _resolve_structure_display(requested: Optional[str]) -> str:
    if requested in structure_service.WEB_INLINE_IDS:
        return requested
    return DEFAULT_STRUCTURE_DISPLAY


def _resolve_structure_analysis(requested: Optional[str]) -> str:
    if requested in structure_service.WEB_ANALYSIS_IDS:
        return requested
    return "off"


def _resolve_web_display(requested: Optional[str]) -> str:
    """Способ отображения для браузерного ридера (по умолчанию — без разбора)."""
    if requested in structure_service.WEB_INLINE_IDS:
        return requested
    return "off"


def _resolve_web_analysis(requested: Optional[str]) -> str:
    """Дополнительное пояснение в окне перевода (дерево/таблица)."""
    if requested in structure_service.WEB_ANALYSIS_IDS:
        return requested
    return "off"


TRANSLATION_MODELS = {"deepseek", "opus"}

MORPHOLOGY_INPUT_MODES = {"boundary", "fields"}


def _resolve_morphology_input_mode(requested: Optional[str]) -> str:
    """Способ ввода морфем в тренировке (по умолчанию — границы)."""
    if requested in MORPHOLOGY_INPUT_MODES:
        return requested
    return "boundary"


def _resolve_translation_model(requested: Optional[str]) -> str:
    """Модель перевода: облачный DeepSeek или локальный OPUS-MT."""
    if requested in TRANSLATION_MODELS:
        return requested
    return "deepseek"


async def _translate_phrases_for_sentence(
    db: AsyncSession,
    user_id: int,
    sentence,
    phrases: list[str],
    backend: str = "deepseek",
) -> dict[str, str]:
    """Переводит фразы одного предложения (кэш + LLM), с учётом расхода."""
    lang = settings.TRANSLATION_TARGET_LANG
    texts: list[str] = []
    for phrase in phrases:
        text = (phrase or "").strip()
        if text and text not in texts:
            texts.append(text)
    if not texts:
        return {}

    source_hash = sentence_cache.text_hash(sentence.sentence)
    translations = await sentence_cache.get_cached_phrase_translations(
        db, sentence.id_sentence, lang, source_hash, texts
    )
    missing = [text for text in texts if text not in translations]
    if missing:
        started = time.perf_counter()
        try:
            result = await translate_phrases(
                missing, target_lang=lang, backend=backend
            )
        except TranslationError as exc:
            log.warning("phrase translation failed: %s", exc)
        else:
            fresh = dict(zip(missing, result.translations))
            translations.update(fresh)
            await sentence_cache.save_phrase_translations(
                db,
                sentence.id_sentence,
                lang=lang,
                source_hash=source_hash,
                translations=fresh,
                provider=result.provider,
                model=result.model,
            )
            await usage_log.record(
                db,
                user_id,
                "phrase_translation",
                provider=result.provider,
                model=result.model,
                duration_ms=int((time.perf_counter() - started) * 1000),
                input_tokens=result.usage.input_tokens,
                output_tokens=result.usage.output_tokens,
                reasoning_tokens=result.usage.reasoning_tokens,
            )
    return translations


async def _attach_phrase_translations(
    db: AsyncSession,
    user_id: int,
    sentences: list,
    structures: dict[int, dict],
    backend: str = "deepseek",
) -> None:
    """Дополняет смысловые группы переводами (LLM + кэш в БД).

    Вызывается только для режима ``table_full``: остальным режимам перевод
    фраз не нужен и лишние токены им ни к чему.
    """
    lang = settings.TRANSLATION_TARGET_LANG
    llm_calls = 0
    total_ms = 0
    tokens_in = tokens_out = tokens_reasoning = 0
    last_model = None
    last_provider = None
    for sentence in sentences:
        structure = structures.get(sentence.id_sentence) or {}
        phrases = structure.get("phrases") or []
        if not phrases:
            continue

        texts: list[str] = []
        for item in phrases:
            text = (item.get("text") or "").strip()
            if text and text not in texts:
                texts.append(text)
        if not texts:
            continue

        source_hash = sentence_cache.text_hash(sentence.sentence)
        translations = await sentence_cache.get_cached_phrase_translations(
            db, sentence.id_sentence, lang, source_hash, texts
        )
        missing = [text for text in texts if text not in translations]

        if missing:
            started = time.perf_counter()
            try:
                result = await translate_phrases(
                    missing, target_lang=lang, backend=backend
                )
            except TranslationError as exc:
                log.warning("phrase translation failed: %s", exc)
            else:
                llm_calls += 1
                total_ms += int((time.perf_counter() - started) * 1000)
                tokens_in += result.usage.input_tokens
                tokens_out += result.usage.output_tokens
                tokens_reasoning += result.usage.reasoning_tokens
                last_model = result.model
                last_provider = result.provider
                fresh = dict(zip(missing, result.translations))
                translations.update(fresh)
                await sentence_cache.save_phrase_translations(
                    db,
                    sentence.id_sentence,
                    lang=lang,
                    source_hash=source_hash,
                    translations=fresh,
                    provider=result.provider,
                    model=result.model,
                )

        for item in phrases:
            text = (item.get("text") or "").strip()
            if text in translations:
                item["translation"] = translations[text]

    if llm_calls:
        await usage_log.record(
            db,
            user_id,
            "phrase_translation",
            provider=last_provider,
            model=last_model,
            duration_ms=total_ms,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            reasoning_tokens=tokens_reasoning,
        )


def _require_bot_token(request: Request) -> None:
    """Проверяет общий секрет, которым сервис бота вызывает внутренние ручки."""
    expected = settings.BOT_API_TOKEN
    if not expected:
        raise HTTPException(
            status_code=503, detail="Telegram bot integration is disabled"
        )
    provided = request.headers.get("x-bot-token") or ""
    if not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid bot token")


def _telegram_deep_link(code: str) -> Optional[str]:
    username = (settings.TELEGRAM_BOT_USERNAME or "").lstrip("@")
    if not username:
        return None
    return f"https://t.me/{username}?start={code}"


@app.post("/api/telegram/link-code", response_model=dto.TelegramLinkCodeOut)
async def create_telegram_link_code(
    request: Request,
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Выдаёт одноразовый код и deep link для привязки Telegram."""
    result = await telegram.create_link_code(
        db,
        current_user.name,
        ttl_minutes=settings.TELEGRAM_LINK_CODE_TTL_MINUTES,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    # Коммитим до ответа: бот может подтвердить код сразу после его выдачи.
    await db.commit()
    return dto.TelegramLinkCodeOut(
        code=result.code,
        deep_link=_telegram_deep_link(result.code),
        expires_at=result.expires_at,
    )


@app.get("/api/telegram/link", response_model=dto.TelegramLinkStatusOut)
async def get_telegram_link(
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    link = await telegram.get_link_by_user(db, current_user.name)
    if link is None:
        return dto.TelegramLinkStatusOut(linked=False)
    return dto.TelegramLinkStatusOut(
        linked=True,
        telegram_username=link.username,
        telegram_first_name=link.first_name,
        linked_at=link.linked_at,
    )


@app.delete("/api/telegram/link")
async def delete_telegram_link(
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_autocommit),
):
    removed = await telegram.unlink_by_user(db, current_user.name)
    await db.commit()
    return {"status": "ok", "removed": removed}


@app.post("/api/telegram/link/confirm", response_model=dto.TelegramConfirmOut)
async def confirm_telegram_link(
    request: Request,
    payload: dto.TelegramConfirmIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Вызывается ботом после /start <code>."""
    _require_bot_token(request)
    result = await telegram.confirm_link(
        db,
        code=payload.code,
        telegram_user_id=payload.telegram_user_id,
        username=payload.username,
        first_name=payload.first_name,
        last_name=payload.last_name,
    )
    await db.commit()
    return dto.TelegramConfirmOut(
        status=result.status, user_name=result.user_name
    )


@app.post("/api/telegram/unlink")
async def unlink_telegram(
    request: Request,
    payload: dto.TelegramUnlinkIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Отвязывает Telegram-аккаунт по его id (вызывается ботом)."""
    _require_bot_token(request)
    removed = await telegram.unlink_by_telegram_id(db, payload.telegram_user_id)
    await db.commit()
    return {"status": "ok", "removed": removed}


@app.get("/api/telegram/context", response_model=dto.TelegramContextOut)
async def get_telegram_context(
    request: Request,
    telegram_user_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Данные для бота: привязан ли аккаунт и список книг пользователя."""
    _require_bot_token(request)
    user_name = await telegram.get_user_name_by_telegram_id(
        db, telegram_user_id
    )
    if not user_name:
        return dto.TelegramContextOut(linked=False)
    books_list = await books.get_user_books_with_stats(db, user_name)
    return dto.TelegramContextOut(
        linked=True,
        user_name=user_name,
        books=[dto.BookWithStatsDTO.model_validate(b) for b in books_list],
    )


@app.post("/api/telegram/book/import", response_model=dto.BookImportOut)
async def import_telegram_book(
    request: Request,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Импорт книги файлом через Telegram-бота."""
    _require_bot_token(request)
    form = await request.form()
    raw_tg_id = form.get("telegram_user_id")
    try:
        telegram_user_id = int(str(raw_tg_id))
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=400, detail="telegram_user_id is required"
        ) from exc

    user_name = await telegram.get_user_name_by_telegram_id(
        db, telegram_user_id
    )
    if not user_name:
        raise HTTPException(status_code=403, detail="Telegram not linked")
    return await _create_book_from_upload(form, user_name, db)


@app.delete("/api/telegram/book/{book_id}")
async def delete_telegram_book(
    request: Request,
    book_id: int,
    telegram_user_id: int,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Удаление книги через Telegram-бота."""
    _require_bot_token(request)
    user_name = await telegram.get_user_name_by_telegram_id(
        db, telegram_user_id
    )
    if not user_name:
        raise HTTPException(status_code=403, detail="Telegram not linked")
    deleted = await books.delete_book(db, user_name, book_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Book not found")
    return {"status": "ok"}


@app.get(
    "/api/settings/structure", response_model=dto.StructureSettingsOut
)
async def get_structure_settings(
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Текущие настройки разбора для сайта и бота."""
    prefs = await user_preferences.get_preferences(db, current_user.user_id)
    dictionaries = await dictionary_repo.list_dictionaries(db)
    selected_dictionary = dictionary_repo.resolve_dictionary(
        prefs.web_dictionary, dictionaries
    )
    return dto.StructureSettingsOut(
        model=_resolve_structure_model(prefs.model),
        display=_resolve_structure_display(prefs.display),
        analysis=_resolve_structure_analysis(prefs.analysis),
        chunks=prefs.chunks,
        web_display=_resolve_web_display(prefs.web_display),
        web_analysis=_resolve_web_analysis(prefs.web_analysis),
        web_chunks=prefs.web_chunks,
        dictionary=selected_dictionary.slug if selected_dictionary else "",
        dictionaries=[
            dictionary_repo.dictionary_to_out(item) for item in dictionaries
        ],
        web_click_select=prefs.web_click_select,
        web_reading_sparkles=prefs.web_reading_sparkles,
        web_reading_hover=prefs.web_reading_hover,
        web_click_underline=prefs.web_click_underline,
        web_click_tts=prefs.web_click_tts,
        web_popup_word_tts=prefs.web_popup_word_tts,
        web_study_words_after_paragraph=(prefs.web_study_words_after_paragraph),
        web_russian_dialogues=prefs.web_russian_dialogues,
        web_sparkle_count=prefs.web_sparkle_count,
        web_sparkle_interval=prefs.web_sparkle_interval,
        web_sparkle_duration=prefs.web_sparkle_duration,
        web_sparkle_brightness=prefs.web_sparkle_brightness,
        web_hover_duration=prefs.web_hover_duration,
        web_hover_brightness=prefs.web_hover_brightness,
        translation_model=_resolve_translation_model(prefs.translation_model),
        web_morphology_input_mode=_resolve_morphology_input_mode(
            prefs.web_morphology_input_mode
        ),
        log_tile_clicks=prefs.log_tile_clicks,
        log_search_queries=prefs.log_search_queries,
        default_model=structure_service.default_model(),
        default_display=DEFAULT_STRUCTURE_DISPLAY,
        models=structure_service.available_models(),
        displays=[
            dto.StructureDisplayOut(**item)
            for item in structure_service.DISPLAY_MODES
        ],
    )


@app.put(
    "/api/settings/structure", response_model=dto.StructureSettingsOut
)
async def update_structure_settings(
    payload: dto.StructureSettingsIn,
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_autocommit),
):
    models_available = structure_service.available_models()
    if payload.model is not None and payload.model not in models_available:
        raise HTTPException(status_code=400, detail="Unknown structure model")
    if (
        payload.display is not None
        and payload.display not in structure_service.WEB_INLINE_IDS
    ):
        raise HTTPException(status_code=400, detail="Unknown display mode")
    if (
        payload.analysis is not None
        and payload.analysis not in structure_service.WEB_ANALYSIS_IDS
    ):
        raise HTTPException(status_code=400, detail="Unknown analysis mode")
    if (
        payload.web_display is not None
        and payload.web_display not in structure_service.DISPLAY_IDS
    ):
        raise HTTPException(status_code=400, detail="Unknown web display mode")
    if (
        payload.web_analysis is not None
        and payload.web_analysis not in structure_service.WEB_ANALYSIS_IDS
    ):
        raise HTTPException(status_code=400, detail="Unknown web analysis mode")
    if (
        payload.translation_model is not None
        and payload.translation_model not in TRANSLATION_MODELS
    ):
        raise HTTPException(status_code=400, detail="Unknown translation model")
    if (
        payload.web_morphology_input_mode is not None
        and payload.web_morphology_input_mode not in MORPHOLOGY_INPUT_MODES
    ):
        raise HTTPException(
            status_code=400, detail="Unknown morphology input mode"
        )
    if payload.dictionary is not None and payload.dictionary != "":
        dictionaries = await dictionary_repo.list_dictionaries(db)
        if not any(item.slug == payload.dictionary for item in dictionaries):
            raise HTTPException(status_code=400, detail="Unknown dictionary")

    current = await user_preferences.get_preferences(db, current_user.user_id)
    await user_preferences.save_preferences(
        db,
        current_user.user_id,
        model=payload.model if payload.model is not None else current.model,
        display=(
            payload.display
            if payload.display is not None
            else current.display
        ),
        chunks=payload.chunks if payload.chunks is not None else current.chunks,
        analysis=(
            payload.analysis
            if payload.analysis is not None
            else current.analysis
        ),
        web_display=(
            payload.web_display
            if payload.web_display is not None
            else current.web_display
        ),
        web_analysis=(
            payload.web_analysis
            if payload.web_analysis is not None
            else current.web_analysis
        ),
        web_chunks=(
            payload.web_chunks
            if payload.web_chunks is not None
            else current.web_chunks
        ),
        web_dictionary=(
            payload.dictionary
            if payload.dictionary is not None
            else current.web_dictionary
        ),
        web_click_select=(
            payload.web_click_select
            if payload.web_click_select is not None
            else current.web_click_select
        ),
        web_reading_sparkles=(
            payload.web_reading_sparkles
            if payload.web_reading_sparkles is not None
            else current.web_reading_sparkles
        ),
        web_reading_hover=(
            payload.web_reading_hover
            if payload.web_reading_hover is not None
            else current.web_reading_hover
        ),
        web_click_underline=(
            payload.web_click_underline
            if payload.web_click_underline is not None
            else current.web_click_underline
        ),
        web_click_tts=(
            payload.web_click_tts
            if payload.web_click_tts is not None
            else current.web_click_tts
        ),
        web_popup_word_tts=(
            payload.web_popup_word_tts
            if payload.web_popup_word_tts is not None
            else current.web_popup_word_tts
        ),
        web_study_words_after_paragraph=(
            payload.web_study_words_after_paragraph
            if payload.web_study_words_after_paragraph is not None
            else current.web_study_words_after_paragraph
        ),
        web_russian_dialogues=(
            payload.web_russian_dialogues
            if payload.web_russian_dialogues is not None
            else current.web_russian_dialogues
        ),
        web_sparkle_count=(
            max(1, min(8, payload.web_sparkle_count))
            if payload.web_sparkle_count is not None
            else current.web_sparkle_count
        ),
        web_sparkle_interval=(
            max(0.5, min(60.0, payload.web_sparkle_interval))
            if payload.web_sparkle_interval is not None
            else current.web_sparkle_interval
        ),
        web_sparkle_duration=(
            max(0.2, min(10.0, payload.web_sparkle_duration))
            if payload.web_sparkle_duration is not None
            else current.web_sparkle_duration
        ),
        web_sparkle_brightness=(
            max(10, min(100, payload.web_sparkle_brightness))
            if payload.web_sparkle_brightness is not None
            else current.web_sparkle_brightness
        ),
        web_hover_duration=(
            max(0.05, min(3.0, payload.web_hover_duration))
            if payload.web_hover_duration is not None
            else current.web_hover_duration
        ),
        web_hover_brightness=(
            max(10, min(100, payload.web_hover_brightness))
            if payload.web_hover_brightness is not None
            else current.web_hover_brightness
        ),
        translation_model=(
            payload.translation_model
            if payload.translation_model is not None
            else current.translation_model
        ),
        web_morphology_input_mode=(
            payload.web_morphology_input_mode
            if payload.web_morphology_input_mode is not None
            else current.web_morphology_input_mode
        ),
        log_tile_clicks=(
            payload.log_tile_clicks
            if payload.log_tile_clicks is not None
            else current.log_tile_clicks
        ),
        log_search_queries=(
            payload.log_search_queries
            if payload.log_search_queries is not None
            else current.log_search_queries
        ),
    )
    return await get_structure_settings(current_user=current_user, db=db)


@app.get("/api/account/usage")
async def get_account_usage(
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    days: int = 30,
):
    """Статистика операций пользователя (разбор и запросы к LLM)."""
    return await usage_log.get_usage_summary(
        db, current_user.user_id, days=max(1, min(days, 365))
    )


@app.get("/api/account/storage")
async def get_account_storage(
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Оценка занятого места в БД по видам объектов пользователя."""
    return await usage_log.get_storage_summary(db, current_user.user_id)


@app.post("/api/activity/tile-click")
async def log_tile_click(
    payload: dto.TileClickLogIn,
    request: Request,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Записывает переход по плитке, если у пользователя включён журнал."""
    username = request.session.get("user")
    if not username:
        return {"recorded": False}
    user_id = await users.aget_user_id(db, username)
    if not user_id:
        return {"recorded": False}
    prefs = await user_preferences.get_preferences(db, user_id)
    if not prefs.log_tile_clicks:
        return {"recorded": False}
    recorded = await activity_log.record_tile_click(
        db,
        user_id,
        url=payload.url,
        tile_id=payload.tile_id,
        tile_name=payload.tile_name,
    )
    return {"recorded": recorded}


@app.post("/api/activity/search")
async def log_search_query(
    payload: dto.SearchQueryLogIn,
    request: Request,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Записывает поисковый запрос, если у пользователя включён журнал."""
    username = request.session.get("user")
    if not username:
        return {"recorded": False}
    user_id = await users.aget_user_id(db, username)
    if not user_id:
        return {"recorded": False}
    prefs = await user_preferences.get_preferences(db, user_id)
    if not prefs.log_search_queries:
        return {"recorded": False}
    recorded = await activity_log.record_search_query(
        db,
        user_id,
        engine=payload.engine,
        query=payload.query,
    )
    return {"recorded": recorded}


@app.get("/api/account/click-log")
async def get_click_log(
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    q: str = "",
    sort: Literal["time", "url", "tile"] = "time",
    order: Literal["asc", "desc"] = "desc",
    limit: int = 100,
    offset: int = 0,
):
    """Журнал переходов по плиткам с фильтром, сортировкой и гистограммой."""
    return await activity_log.get_tile_click_log(
        db,
        current_user.user_id,
        q=q,
        sort=sort,
        order=order,
        limit=limit,
        offset=offset,
    )


@app.delete("/api/account/click-log")
async def clear_click_log(
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Очищает историю переходов по плиткам."""
    removed = await activity_log.clear_tile_click_log(
        db, current_user.user_id
    )
    return {"removed": removed}


@app.get("/api/account/search-log")
async def get_search_log(
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    q: str = "",
    engine: str = "",
    sort: Literal["time", "query", "engine"] = "time",
    order: Literal["asc", "desc"] = "desc",
    limit: int = 100,
    offset: int = 0,
):
    """Журнал поисковых запросов с фильтром, сортировкой и гистограммой."""
    return await activity_log.get_search_query_log(
        db,
        current_user.user_id,
        q=q,
        engine=engine,
        sort=sort,
        order=order,
        limit=limit,
        offset=offset,
    )


@app.delete("/api/account/search-log")
async def clear_search_log(
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Очищает историю поисковых запросов."""
    removed = await activity_log.clear_search_query_log(
        db, current_user.user_id
    )
    return {"removed": removed}


async def require_admin(
    current_user: models.User = Depends(get_current_user),
) -> models.User:
    if current_user.name != "admin":
        raise HTTPException(
            status_code=403, detail="Доступ только для администратора"
        )
    return current_user


@app.post("/api/training/morphology/task")
async def morphology_task(
    payload: Optional[dto.MorphologyTaskIn] = None,
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Сгенерировать слово для тренировки по морфологии."""
    excluded: list[str] = []
    if payload is not None:
        for item in payload.exclude_words:
            word = (item or "").strip().lower()
            if word and word not in excluded:
                excluded.append(word)
    recent_words = (
        await db.execute(
            select(models.TrainingAttempt.word)
            .where(
                models.TrainingAttempt.user_id == current_user.user_id,
                models.TrainingAttempt.section == "morphology",
            )
            .order_by(models.TrainingAttempt.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    for word in recent_words:
        word = (word or "").strip().lower()
        if word and word not in excluded:
            excluded.append(word)

    started = time.perf_counter()
    try:
        result = await generate_morphology_word(exclude=excluded)
    except TranslationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    duration_ms = int((time.perf_counter() - started) * 1000)
    await usage_log.record(
        db,
        current_user.user_id,
        "morphology",
        provider=result.provider,
        model=result.model,
        duration_ms=duration_ms,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        reasoning_tokens=result.usage.reasoning_tokens,
    )
    return {"word": result.word}


@app.post(
    "/api/training/morphology/check",
    response_model=dto.MorphologyCheckOut,
)
async def morphology_check(
    payload: dto.MorphologyCheckIn,
    current_user: models.User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Проверить разбор слова по морфемам и сохранить ответ."""
    word = (payload.word or "").strip().lower()
    if not word:
        raise HTTPException(status_code=400, detail="Слово не задано")
    morphemes: list[dict] = []
    for item in payload.morphemes:
        text = item.text.strip().lower()
        if not text:
            continue
        if item.type not in MORPHEME_TYPES:
            raise HTTPException(
                status_code=400, detail="Неизвестный тип морфемы"
            )
        morphemes.append({"text": text, "type": item.type})
    if not morphemes:
        raise HTTPException(
            status_code=400, detail="Укажите морфемы слова"
        )

    started = time.perf_counter()
    try:
        result = await check_morphology(word, morphemes)
    except TranslationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    duration_ms = int((time.perf_counter() - started) * 1000)
    await usage_log.record(
        db,
        current_user.user_id,
        "morphology",
        provider=result.provider,
        model=result.model,
        duration_ms=duration_ms,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        reasoning_tokens=result.usage.reasoning_tokens,
    )
    db.add(
        models.TrainingAttempt(
            user_id=current_user.user_id,
            section="morphology",
            word=word,
            user_answer=morphemes,
            correct_answer=result.morphemes,
            correct_percent=float(result.percent),
            grade=result.grade,
            feedback=result.feedback or None,
        )
    )
    await db.flush()
    return dto.MorphologyCheckOut(
        word=word,
        correct_morphemes=[
            dto.MorphologyMorpheme(**item)
            for item in result.morphemes
        ],
        percent=result.percent,
        grade=result.grade,
        feedback=result.feedback or None,
    )


@app.get("/api/admin/training/summary")
async def admin_training_summary(
    days: int = 30,
    current_user: models.User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Статистика тренировок по пользователям и дням (для admin)."""
    days = max(1, min(days, 365))
    since = datetime.utcnow() - timedelta(days=days)
    A = models.TrainingAttempt
    U = models.User
    stmt = (
        select(
            A.user_id,
            U.name,
            func.date_trunc("day", A.created_at).label("day"),
            func.count(A.id),
            func.avg(A.correct_percent),
            func.sum(A.grade),
        )
        .join(U, U.user_id == A.user_id)
        .where(A.created_at >= since)
        .group_by(A.user_id, U.name, "day")
        .order_by(U.name, "day")
    )
    rows = (await db.execute(stmt)).all()
    users: dict[int, dict] = {}
    for (user_id, username, day, count, avg_percent, grade_sum) in rows:
        entry = users.setdefault(
            user_id,
            {
                "user_id": user_id,
                "username": username,
                "total_attempts": 0,
                "percent_sum": 0.0,
                "grade_sum": 0,
                "daily": {},
            },
        )
        cnt = int(count or 0)
        pct = float(avg_percent or 0)
        gsum = int(grade_sum or 0)
        entry["total_attempts"] += cnt
        entry["percent_sum"] += pct * cnt
        entry["grade_sum"] += gsum
        date_key = day.strftime("%Y-%m-%d") if day else None
        daily = entry["daily"].setdefault(
            date_key,
            {"date": date_key, "count": 0, "percent_sum": 0.0, "grade_sum": 0},
        )
        daily["count"] += cnt
        daily["percent_sum"] += pct * cnt
        daily["grade_sum"] += gsum

    result_users = []
    for entry in users.values():
        total = entry["total_attempts"] or 0
        daily_rows = []
        for daily in sorted(
            entry["daily"].values(), key=lambda item: item["date"] or ""
        ):
            cnt = daily["count"] or 0
            daily_rows.append(
                {
                    "date": daily["date"],
                    "count": cnt,
                    "avg_percent": (
                        round(daily["percent_sum"] / cnt, 1) if cnt else 0.0
                    ),
                    "avg_grade": (
                        round(daily["grade_sum"] / cnt, 2) if cnt else 0.0
                    ),
                    "grade_sum": daily["grade_sum"],
                }
            )
        result_users.append(
            {
                "user_id": entry["user_id"],
                "username": entry["username"],
                "total_attempts": total,
                "avg_percent": (
                    round(entry["percent_sum"] / total, 1) if total else 0.0
                ),
                "avg_grade": (
                    round(entry["grade_sum"] / total, 2) if total else 0.0
                ),
                "grade_sum": entry["grade_sum"],
                "daily": daily_rows,
            }
        )
    return {"days": days, "users": result_users}


@app.get("/api/admin/training/attempts")
async def admin_training_attempts(
    user_id: Optional[int] = None,
    days: int = 30,
    section: Optional[str] = None,
    limit: int = 200,
    current_user: models.User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Список ответов пользователей в тренировках (для admin)."""
    days = max(1, min(days, 365))
    limit = max(1, min(limit, 1000))
    since = datetime.utcnow() - timedelta(days=days)
    A = models.TrainingAttempt
    U = models.User
    stmt = (
        select(A, U.name)
        .join(U, U.user_id == A.user_id)
        .where(A.created_at >= since)
        .order_by(A.created_at.desc())
        .limit(limit)
    )
    if user_id is not None:
        stmt = stmt.where(A.user_id == user_id)
    if section:
        stmt = stmt.where(A.section == section)
    rows = (await db.execute(stmt)).all()
    return [
        {
            "id": attempt.id,
            "user_id": attempt.user_id,
            "username": username,
            "section": attempt.section,
            "word": attempt.word,
            "user_answer": attempt.user_answer,
            "correct_answer": attempt.correct_answer,
            "percent": attempt.correct_percent,
            "grade": attempt.grade,
            "feedback": attempt.feedback,
            "created_at": (
                attempt.created_at.isoformat()
                if attempt.created_at
                else None
            ),
        }
        for attempt, username in rows
    ]


@app.post("/api/structure/preview")
async def structure_preview(
    payload: dto.StructurePreviewIn,
    current_user: models.User = Depends(get_current_user),
):
    """Разбор произвольного текста для превью на сайте."""
    try:
        return await anyio.to_thread.run_sync(
            structure_service.parse_sentence, payload.text, payload.model
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post(
    "/api/book/paragraph/structures",
    response_model=dto.BookStructuresOut,
)
async def book_paragraph_structures(
    request: Request,
    payload: dto.BookStructuresIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Разбор всех предложений абзаца для браузерного ридера."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="User not authenticated")

    book = await books.get_book(db, payload.id_book, user_name)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    sentences = await books.get_paragraph(
        db,
        id_book=payload.id_book,
        id_paragraph=payload.id_paragraph,
        user_name=user_name,
    )
    user_id = await users.aget_user_id(db, user_name)
    prefs = await user_preferences.get_preferences(db, user_id)
    effective_model = _resolve_structure_model(payload.model or prefs.model)
    if effective_model is None:
        raise HTTPException(
            status_code=503, detail="No structure models installed"
        )

    structures: dict[int, dict] = {}
    parse_started = time.perf_counter()
    for sentence in sentences:
        sentence_text = sentence.sentence
        if prefs.web_russian_dialogues:
            sentence_text = to_russian_dialogue(sentence_text)
        try:
            structures[sentence.id_sentence] = await anyio.to_thread.run_sync(
                structure_service.parse_sentence,
                sentence_text,
                effective_model,
            )
        except (ValueError, RuntimeError) as exc:
            log.warning("structure failed: %s", exc)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    await usage_log.record(
        db,
        user_id,
        "structure",
        provider="spacy",
        model=effective_model,
        duration_ms=int((time.perf_counter() - parse_started) * 1000),
    )

    display = _resolve_web_display(prefs.web_display)
    analysis = _resolve_web_analysis(prefs.web_analysis)
    dictionaries = await dictionary_repo.list_dictionaries(db)
    selected_dictionary = dictionary_repo.resolve_dictionary(
        prefs.web_dictionary, dictionaries
    )

    return dto.BookStructuresOut(
        model=effective_model,
        display=display,
        analysis=analysis,
        chunks=prefs.web_chunks,
        dictionary=(
            dictionary_repo.dictionary_to_out(selected_dictionary)
            if selected_dictionary
            else None
        ),
        click_select=prefs.web_click_select,
        reading_sparkles=prefs.web_reading_sparkles,
        reading_hover=prefs.web_reading_hover,
        click_underline=prefs.web_click_underline,
        click_tts=prefs.web_click_tts,
        popup_word_tts=prefs.web_popup_word_tts,
        study_words_after_paragraph=prefs.web_study_words_after_paragraph,
        russian_dialogues=prefs.web_russian_dialogues,
        sparkle_count=prefs.web_sparkle_count,
        sparkle_interval=prefs.web_sparkle_interval,
        sparkle_duration=prefs.web_sparkle_duration,
        sparkle_brightness=prefs.web_sparkle_brightness,
        hover_duration=prefs.web_hover_duration,
        hover_brightness=prefs.web_hover_brightness,
        structures=structures,
    )


@app.post(
    "/api/book/sentence/translation",
    response_model=dto.BookTranslationOut,
)
async def book_sentence_translation(
    request: Request,
    payload: dto.BookTranslationIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Перевод одного предложения для всплывающего окна в ридере."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="User not authenticated")

    sentence = await books.get_sentence(db, payload.id_sentence, user_name)
    if sentence is None:
        raise HTTPException(status_code=404, detail="Sentence not found")

    user_id = await users.aget_user_id(db, user_name)
    prefs = await user_preferences.get_preferences(db, user_id)
    backend = _resolve_translation_model(prefs.translation_model)
    lang = settings.TRANSLATION_TARGET_LANG
    cached = await sentence_cache.get_cached_translations(
        db, [sentence], lang
    )
    if sentence.id_sentence in cached:
        return dto.BookTranslationOut(
            id_sentence=sentence.id_sentence,
            translation=cached[sentence.id_sentence],
        )

    try:
        started = time.perf_counter()
        result = await translate_sentences(
            [sentence.sentence], target_lang=lang, backend=backend
        )
    except TranslationError as exc:
        log.warning("translation failed: %s", exc)
        raise HTTPException(
            status_code=503, detail=f"Translation unavailable: {exc}"
        ) from exc
    await usage_log.record(
        db,
        user_id,
        "translation",
        provider=result.provider,
        model=result.model,
        duration_ms=int((time.perf_counter() - started) * 1000),
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        reasoning_tokens=result.usage.reasoning_tokens,
    )

    saved = await sentence_cache.save_translations(
        db,
        [sentence],
        result.translations,
        lang=lang,
        provider=result.provider,
        model=result.model,
    )
    return dto.BookTranslationOut(
        id_sentence=sentence.id_sentence,
        translation=saved.get(sentence.id_sentence),
    )


@app.post(
    "/api/book/sentence/phrase-translations",
    response_model=dto.PhraseTranslationsOut,
)
async def book_sentence_phrase_translations(
    request: Request,
    payload: dto.PhraseTranslationsIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Ленивый перевод смысловых групп одного предложения (для таблицы)."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="User not authenticated")
    if len(payload.phrases) > 200:
        raise HTTPException(status_code=400, detail="Too many phrases")

    sentence = await books.get_sentence(db, payload.id_sentence, user_name)
    if sentence is None:
        raise HTTPException(status_code=404, detail="Sentence not found")

    user_id = await users.aget_user_id(db, user_name)
    prefs = await user_preferences.get_preferences(db, user_id)
    translations = await _translate_phrases_for_sentence(
        db,
        user_id,
        sentence,
        payload.phrases,
        backend=_resolve_translation_model(prefs.translation_model),
    )
    return dto.PhraseTranslationsOut(translations=translations)


@app.post(
    "/api/book/sentence/explain",
    response_model=dto.BookExplainOut,
)
async def book_sentence_explain(
    request: Request,
    payload: dto.BookExplainIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """LLM-разбор предложения для браузерного ридера (DeepSeek + кэш)."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="User not authenticated")

    sentence = await books.get_sentence(db, payload.id_sentence, user_name)
    if sentence is None:
        raise HTTPException(status_code=404, detail="Sentence not found")

    book = await books.get_book(db, sentence.id_book, user_name)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    lang = settings.TRANSLATION_TARGET_LANG
    source_hash = sentence_cache.text_hash(
        sentence.sentence + "\n" + book.book_name
    )
    cached = await sentence_cache.get_cached_explanation(
        db, sentence.id_sentence, lang, source_hash
    )
    if cached:
        return dto.BookExplainOut(explanation=cached)

    try:
        started = time.perf_counter()
        result = await explain_sentence(sentence.sentence, book.book_name)
    except TranslationError as exc:
        log.warning("explanation failed: %s", exc)
        raise HTTPException(
            status_code=503, detail=f"Explanation unavailable: {exc}"
        ) from exc
    user_id = await users.aget_user_id(db, user_name)
    await usage_log.record(
        db,
        user_id,
        "explanation",
        provider=result.provider,
        model=result.model,
        duration_ms=int((time.perf_counter() - started) * 1000),
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        reasoning_tokens=result.usage.reasoning_tokens,
    )

    await sentence_cache.save_explanation(
        db,
        sentence.id_sentence,
        lang=lang,
        source_hash=source_hash,
        text=result.text,
        provider=result.provider,
        model=result.model,
    )
    return dto.BookExplainOut(explanation=result.text)


@app.get(
    "/api/telegram/book/{book_id}/paragraph/{paragraph}",
    response_model=dto.TelegramParagraphOut,
)
async def get_telegram_book_paragraph(
    request: Request,
    book_id: int,
    paragraph: int,
    telegram_user_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Один параграф книги для бота: текст, границы и слова на изучении."""
    _require_bot_token(request)
    user_name = await telegram.get_user_name_by_telegram_id(
        db, telegram_user_id
    )
    if not user_name:
        raise HTTPException(status_code=403, detail="Telegram not linked")

    book = await books.get_book(db, book_id, user_name)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    sentences = await books.get_paragraph(
        db, id_book=book_id, id_paragraph=paragraph, user_name=user_name
    )
    cached = await sentence_cache.get_cached_translations(
        db, sentences, settings.TRANSLATION_TARGET_LANG
    )
    user_id = await users.aget_user_id(db, user_name)
    prefs = await user_preferences.get_preferences(db, user_id)
    effective_model = _resolve_structure_model(prefs.model)
    effective_display = _resolve_structure_display(prefs.display)
    effective_analysis = _resolve_structure_analysis(prefs.analysis)
    text = " ".join(s.sentence for s in sentences)
    study_words = (
        await syllables.get_user_syllables_in_text(
            db, text=text, username=user_name
        )
        if text
        else []
    )

    return dto.TelegramParagraphOut(
        book_id=book.id_book,
        book_name=book.book_name,
        paragraph=paragraph,
        min_paragraph=book.Min_Paragraph_Number,
        max_paragraph=book.Max_Paragraph_Number,
        current_paragraph=book.current_paragraph,
        sentences=[
            dto.TelegramSentenceOut(
                id=sentence.id_sentence,
                text=sentence.sentence,
                translation=cached.get(sentence.id_sentence),
                study_words=words,
            )
            for sentence, words in zip(
                sentences, _study_words_per_sentence(sentences, study_words)
            )
        ],
        structure_model=effective_model,
        structure_display=effective_display,
        structure_analysis=effective_analysis,
        structure_chunks=prefs.chunks,
    )


@app.post(
    "/api/telegram/book/{book_id}/paragraph/{paragraph}/translations",
    response_model=dto.TelegramTranslationsOut,
)
async def translate_telegram_book_paragraph(
    request: Request,
    book_id: int,
    paragraph: int,
    payload: dto.TelegramTranslateIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Догружает и кэширует переводы предложений абзаца (построчно)."""
    _require_bot_token(request)
    user_name = await telegram.get_user_name_by_telegram_id(
        db, payload.telegram_user_id
    )
    if not user_name:
        raise HTTPException(status_code=403, detail="Telegram not linked")

    book = await books.get_book(db, book_id, user_name)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    sentences = await books.get_paragraph(
        db, id_book=book_id, id_paragraph=paragraph, user_name=user_name
    )
    if not sentences:
        return dto.TelegramTranslationsOut()

    user_id = await users.aget_user_id(db, user_name)
    prefs = await user_preferences.get_preferences(db, user_id)
    backend = _resolve_translation_model(prefs.translation_model)
    lang = settings.TRANSLATION_TARGET_LANG
    cached = await sentence_cache.get_cached_translations(db, sentences, lang)
    missing = [s for s in sentences if s.id_sentence not in cached]

    if missing:
        try:
            started = time.perf_counter()
            result = await translate_sentences(
                [s.sentence for s in missing],
                target_lang=lang,
                backend=backend,
            )
        except TranslationError as exc:
            log.warning("translation failed: %s", exc)
            raise HTTPException(
                status_code=503, detail=f"Translation unavailable: {exc}"
            ) from exc
        user_id = await users.aget_user_id(db, user_name)
        await usage_log.record(
            db,
            user_id,
            "translation",
            provider=result.provider,
            model=result.model,
            duration_ms=int((time.perf_counter() - started) * 1000),
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
            reasoning_tokens=result.usage.reasoning_tokens,
        )

        saved = await sentence_cache.save_translations(
            db,
            missing,
            result.translations,
            lang=lang,
            provider=result.provider,
            model=result.model,
        )
        cached.update(saved)

    return dto.TelegramTranslationsOut(
        translations={
            s.id_sentence: cached[s.id_sentence]
            for s in sentences
            if s.id_sentence in cached
        }
    )


@app.post(
    "/api/telegram/book/{book_id}/paragraph/{paragraph}/structures",
    response_model=dto.TelegramStructuresOut,
)
async def telegram_paragraph_structures(
    request: Request,
    book_id: int,
    paragraph: int,
    payload: dto.TelegramStructuresIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Синтаксический разбор всех предложений абзаца (без LLM, без кэша)."""
    _require_bot_token(request)
    user_name = await telegram.get_user_name_by_telegram_id(
        db, payload.telegram_user_id
    )
    if not user_name:
        raise HTTPException(status_code=403, detail="Telegram not linked")

    book = await books.get_book(db, book_id, user_name)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    sentences = await books.get_paragraph(
        db, id_book=book_id, id_paragraph=paragraph, user_name=user_name
    )
    user_id = await users.aget_user_id(db, user_name)
    prefs = await user_preferences.get_preferences(db, user_id)
    effective_model = _resolve_structure_model(payload.model or prefs.model)
    if effective_model is None:
        raise HTTPException(
            status_code=503, detail="No structure models installed"
        )

    structures: dict[int, dict] = {}
    parse_started = time.perf_counter()
    for sentence in sentences:
        try:
            structures[sentence.id_sentence] = await anyio.to_thread.run_sync(
                structure_service.parse_sentence,
                sentence.sentence,
                effective_model,
            )
        except (ValueError, RuntimeError) as exc:
            log.warning("structure failed: %s", exc)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    await usage_log.record(
        db,
        user_id,
        "structure",
        provider="spacy",
        model=effective_model,
        duration_ms=int((time.perf_counter() - parse_started) * 1000),
    )

    display = _resolve_structure_display(prefs.display)
    analysis = _resolve_structure_analysis(prefs.analysis)
    if analysis == "table_full":
        await _attach_phrase_translations(
            db,
            user_id,
            sentences,
            structures,
            backend=_resolve_translation_model(prefs.translation_model),
        )

    return dto.TelegramStructuresOut(
        model=effective_model,
        display=display,
        analysis=analysis,
        chunks=prefs.chunks,
        structures=structures,
    )


@app.post("/api/telegram/sentence/audio")
async def telegram_sentence_audio(
    request: Request,
    payload: dto.TelegramSentenceAudioIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Озвучка одного предложения с кэшем mp3 в базе."""
    _require_bot_token(request)
    user_name = await telegram.get_user_name_by_telegram_id(
        db, payload.telegram_user_id
    )
    if not user_name:
        raise HTTPException(status_code=403, detail="Telegram not linked")

    sentence = await books.get_sentence(db, payload.sentence_id, user_name)
    if sentence is None:
        raise HTTPException(status_code=404, detail="Sentence not found")

    lang = (payload.lang or "en").strip()
    if not re.fullmatch(r"[A-Za-z]{2}(-[A-Za-z]{2,})?", lang):
        raise HTTPException(status_code=400, detail="Unsupported language")

    source_hash = sentence_cache.text_hash(sentence.sentence)
    cached_audio = await sentence_cache.get_cached_audio(
        db, sentence.id_sentence, lang, source_hash
    )
    if cached_audio is not None:
        return Response(
            content=cached_audio.content,
            media_type=cached_audio.content_type,
            headers={"X-TTS-Cache": "hit"},
        )

    def _make_tts() -> bytes:
        tts = gtts.gTTS(text=sentence.sentence, lang=lang)
        buffer = BytesIO()
        tts.write_to_fp(buffer)
        return buffer.getvalue()

    try:
        audio = await anyio.to_thread.run_sync(_make_tts)
    except Exception as exc:  # noqa: BLE001 - внешний сервис
        log.warning("tts failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"TTS error: {exc}") from exc

    await sentence_cache.save_audio(
        db,
        sentence.id_sentence,
        lang=lang,
        source_hash=source_hash,
        content=audio,
        content_type="audio/mpeg",
    )
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"X-TTS-Cache": "miss"},
    )


@app.post(
    "/api/telegram/sentence/explain",
    response_model=dto.TelegramExplanationOut,
)
async def telegram_sentence_explain(
    request: Request,
    payload: dto.TelegramSentenceExplainIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """LLM-разбор предложения: идиомы, отсылки, структура, конструкции."""
    _require_bot_token(request)
    user_name = await telegram.get_user_name_by_telegram_id(
        db, payload.telegram_user_id
    )
    if not user_name:
        raise HTTPException(status_code=403, detail="Telegram not linked")

    sentence = await books.get_sentence(db, payload.sentence_id, user_name)
    if sentence is None:
        raise HTTPException(status_code=404, detail="Sentence not found")

    book = await books.get_book(db, sentence.id_book, user_name)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    lang = settings.TRANSLATION_TARGET_LANG
    source_hash = sentence_cache.text_hash(
        sentence.sentence + "\n" + book.book_name
    )
    cached = await sentence_cache.get_cached_explanation(
        db, sentence.id_sentence, lang, source_hash
    )
    if cached:
        return dto.TelegramExplanationOut(explanation=cached)

    try:
        started = time.perf_counter()
        result = await explain_sentence(sentence.sentence, book.book_name)
    except TranslationError as exc:
        log.warning("explanation failed: %s", exc)
        raise HTTPException(
            status_code=503, detail=f"Explanation unavailable: {exc}"
        ) from exc
    user_id = await users.aget_user_id(db, user_name)
    await usage_log.record(
        db,
        user_id,
        "explanation",
        provider=result.provider,
        model=result.model,
        duration_ms=int((time.perf_counter() - started) * 1000),
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        reasoning_tokens=result.usage.reasoning_tokens,
    )

    await sentence_cache.save_explanation(
        db,
        sentence.id_sentence,
        lang=lang,
        source_hash=source_hash,
        text=result.text,
        provider=result.provider,
        model=result.model,
    )
    return dto.TelegramExplanationOut(explanation=result.text)


@app.post("/api/telegram/book/position")
async def save_telegram_book_position(
    request: Request,
    payload: dto.TelegramPositionIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Сохраняет позицию чтения из бота (общий прогресс с сайтом)."""
    _require_bot_token(request)
    user_name = await telegram.get_user_name_by_telegram_id(
        db, payload.telegram_user_id
    )
    if not user_name:
        raise HTTPException(status_code=403, detail="Telegram not linked")

    book = await books.get_book(db, payload.book_id, user_name)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    await books.save_book_position(
        db,
        id_book=payload.book_id,
        new_current_paragraph=payload.paragraph,
        user_name=user_name,
    )
    return {"status": "ok"}


@app.post("/api/telegram/tts")
async def telegram_text_to_speech(
    request: Request,
    payload: TTSIn,
):
    """Озвучка текста для бота (доступ по общему секрету)."""
    _require_bot_token(request)

    text = (payload.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text is empty")

    try:

        def _make_tts():
            tts = gtts.gTTS(text=text, lang=payload.lang or "en")
            buf = BytesIO()
            tts.write_to_fp(buf)
            buf.seek(0)
            return buf

        buf = await anyio.to_thread.run_sync(_make_tts)
        return StreamingResponse(buf, media_type="audio/mpeg")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS error: {e}")


MAX_USER_FILE_SIZE = 20 * 1024 * 1024


@app.get("/api/files", response_model=dto.UserFilesOut)
async def list_user_files_endpoint(
    request: Request,
    folder_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """Список файлов и папок в указанной папке (или в корне)."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    result = await user_files.list_items(db, user_name, folder_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Folder not found")
    return result


@app.post("/api/files/folders", response_model=dto.UserFileItemOut)
async def create_user_folder_endpoint(
    request: Request,
    payload: dto.FileFolderIn,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Создаёт папку в корне или в указанной папке."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    try:
        return await user_files.create_folder(
            db, user_name, payload.name, payload.parent_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/files/upload", response_model=list[dto.UserFileItemOut])
async def upload_user_files_endpoint(
    request: Request,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Загружает один или несколько файлов в текущую папку."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    form = await request.form()
    raw_folder = form.get("folder_id")
    folder_id = None
    if raw_folder not in (None, ""):
        try:
            folder_id = int(str(raw_folder))
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=400, detail="Invalid folder_id"
            ) from exc

    uploads = list(form.getlist("files")) + list(form.getlist("file"))
    if not uploads:
        raise HTTPException(status_code=400, detail="No files provided")

    prepared = []
    for upload in uploads:
        if upload is None or not hasattr(upload, "read"):
            continue
        filename = getattr(upload, "filename", None) or "file"
        content = await upload.read()
        if len(content) > MAX_USER_FILE_SIZE:
            max_mb = MAX_USER_FILE_SIZE // (1024 * 1024)
            raise HTTPException(
                status_code=413,
                detail=f"File is too large (max {max_mb} MB)",
            )
        prepared.append(
            (
                filename,
                content,
                getattr(upload, "content_type", None),
            )
        )
    if not prepared:
        raise HTTPException(status_code=400, detail="No files provided")

    created = []
    try:
        for filename, content, content_type in prepared:
            created.append(
                await user_files.save_file(
                    db,
                    user_name,
                    folder_id,
                    filename,
                    content,
                    content_type,
                )
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return created


@app.get("/api/files/{file_id}/download")
async def download_user_file_endpoint(
    request: Request,
    file_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Скачивает файл текущего пользователя."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    result = await user_files.get_file_for_download(db, user_name, file_id)
    if result is None:
        raise HTTPException(status_code=404, detail="File not found")
    name, content, mime_type = result
    fallback = (
        name.encode("ascii", "ignore").decode().replace('"', "")
        or "download"
    )
    disposition = (
        f'attachment; filename="{fallback}"; '
        f"filename*=UTF-8''{quote(name)}"
    )
    return Response(
        content=content,
        media_type=mime_type,
        headers={"Content-Disposition": disposition},
    )


@app.delete("/api/files/{file_id}")
async def delete_user_file_endpoint(
    request: Request,
    file_id: int,
    db: AsyncSession = Depends(get_db_autocommit),
):
    """Удаляет файл или папку (вместе со всем содержимым)."""
    user_name = request.session.get("user")
    if not user_name:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    deleted = await user_files.delete_item(db, user_name, file_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        ssl_certfile="localhost+3.pem",
        ssl_keyfile="localhost+3-key.pem",
        proxy_headers=True,
        forwarded_allow_ips="*",
        workers=20,
    )
