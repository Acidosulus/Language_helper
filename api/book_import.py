"""Импорт книг из TXT, FB2 и EPUB в абзацы и предложения.

Модуль не работает с БД: он превращает байты файла в ``ParsedBook``,
где абзацы уже разбиты на предложения. Сохранение выполняет
``db.books.create_book``.
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional

from bs4 import BeautifulSoup

SUPPORTED_EXTENSIONS = {".txt", ".fb2", ".epub"}
MAX_BOOK_FILE_SIZE = 20 * 1024 * 1024
MAX_UNPACKED_BOOK_SIZE = 100 * 1024 * 1024
MAX_BOOK_NAME_LENGTH = 512

_SENTENCE_END_RE = re.compile(r'([.!?\u2026]+["\'\u00bb)\]\u201d\u2019]*)\s+')
_ABBREVIATIONS = {
    "mr.",
    "mrs.",
    "ms.",
    "dr.",
    "prof.",
    "sr.",
    "jr.",
    "st.",
    "vs.",
    "etc.",
    "fig.",
    "vol.",
    "no.",
    "ch.",
    "e.g.",
    "i.e.",
}
_EPUB_BLOCK_TAGS = {
    "p",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "blockquote",
}
_EPUB_HTML_TYPES = {"application/xhtml+xml", "text/html"}


class BookImportError(ValueError):
    """Ошибка разбора загруженного файла книги."""


@dataclass(frozen=True)
class ParsedBook:
    title: str
    paragraphs: list[list[str]]

    @property
    def sentence_count(self) -> int:
        return sum(len(paragraph) for paragraph in self.paragraphs)


def parse_book(
    data: bytes,
    filename: str,
    title_override: Optional[str] = None,
) -> ParsedBook:
    """Разбирает файл книги и возвращает название и абзацы предложений."""
    if not data:
        raise BookImportError("Файл пустой")
    if len(data) > MAX_BOOK_FILE_SIZE:
        raise BookImportError(
            f"Файл слишком большой (максимум {MAX_BOOK_FILE_SIZE // (1024 * 1024)} МБ)"
        )

    extension = _file_extension(filename)
    if extension not in SUPPORTED_EXTENSIONS:
        raise BookImportError(
            "Формат файла не поддерживается. Используйте .txt, .fb2 или .epub"
        )

    if extension == ".txt":
        parsed_title, raw_paragraphs = _parse_txt(data)
    elif extension == ".fb2":
        parsed_title, raw_paragraphs = _parse_fb2(data)
    else:
        parsed_title, raw_paragraphs = _parse_epub(data)

    title = (
        (title_override or "").strip()
        or parsed_title
        or _file_stem(filename)
        or "Без названия"
    )[:MAX_BOOK_NAME_LENGTH]

    paragraphs: list[list[str]] = []
    for raw_paragraph in raw_paragraphs:
        sentences = split_sentences(raw_paragraph)
        if sentences:
            paragraphs.append(sentences)

    if not paragraphs:
        raise BookImportError("В файле не найден текст книги")

    return ParsedBook(title=title, paragraphs=paragraphs)


def split_sentences(text: str) -> list[str]:
    """Разбивает абзац на предложения, не ломая частые сокращения."""
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []

    parts: list[str] = []
    start = 0
    for match in _SENTENCE_END_RE.finditer(normalized):
        sentence = normalized[start : match.end(1)].strip()
        if sentence:
            parts.append(sentence)
        start = match.end()
    tail = normalized[start:].strip()
    if tail:
        parts.append(tail)

    sentences: list[str] = []
    for part in parts:
        if sentences and _ends_with_abbreviation(sentences[-1]):
            sentences[-1] = f"{sentences[-1]} {part}"
        else:
            sentences.append(part)
    return sentences


def _ends_with_abbreviation(sentence: str) -> bool:
    stripped = sentence.rstrip("\"')]\u00bb\u201d\u2019")
    if not stripped:
        return False
    token = stripped.rsplit(None, 1)[-1].lstrip("\"'([\u00ab\u201e").lower()
    if token in _ABBREVIATIONS:
        return True
    return bool(re.fullmatch(r"[a-zа-я]\.", token))


def _file_extension(filename: str) -> str:
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if "." not in name:
        return ""
    return "." + name.rsplit(".", 1)[-1].lower()


def _file_stem(filename: str) -> str:
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if "." in name:
        name = name.rsplit(".", 1)[0]
    return name.strip()


def _decode_text(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig", errors="replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    for encoding in ("utf-8", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _parse_txt(data: bytes) -> tuple[Optional[str], list[str]]:
    text = _decode_text(data).replace("\r\n", "\n").replace("\r", "\n")
    blocks = [
        block.strip() for block in re.split(r"\n\s*\n+", text) if block.strip()
    ]
    if len(blocks) == 1 and "\n" in blocks[0]:
        lines = [line.strip() for line in blocks[0].split("\n") if line.strip()]
        if len(lines) > 1:
            sentence_lines = sum(
                1
                for line in lines
                if re.search(r'[.!?\u2026]["\'\u00bb)\]\u201d\u2019]*$', line)
            )
            if sentence_lines / len(lines) >= 0.6:
                blocks = lines
    paragraphs = [re.sub(r"\s*\n\s*", " ", block).strip() for block in blocks]
    return None, [paragraph for paragraph in paragraphs if paragraph]


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].rsplit(":", 1)[-1]


def _inline_text(element: ET.Element) -> str:
    return " ".join("".join(element.itertext()).split())


def _parse_fb2(data: bytes) -> tuple[Optional[str], list[str]]:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise BookImportError(
            "Не удалось прочитать FB2: файл повреждён"
        ) from exc

    title: Optional[str] = None
    for element in root.iter():
        if _local_name(element.tag) == "book-title":
            title = _inline_text(element)
            if title:
                break

    paragraphs: list[str] = []
    for element in root.iter():
        if _local_name(element.tag) != "body":
            continue
        for child in element.iter():
            if _local_name(child.tag) not in {"p", "v", "subtitle"}:
                continue
            text = _inline_text(child)
            if text:
                paragraphs.append(text)
    return title, paragraphs


def _parse_epub(data: bytes) -> tuple[Optional[str], list[str]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise BookImportError(
            "Не удалось прочитать EPUB: файл повреждён"
        ) from exc

    with archive:
        infos = archive.infolist()
        if sum(info.file_size for info in infos) > MAX_UNPACKED_BOOK_SIZE:
            raise BookImportError("EPUB слишком большой после распаковки")
        names = {info.filename for info in infos}

        opf_path = _epub_opf_path(archive, names)
        if not opf_path:
            raise BookImportError("В EPUB не найден файл метаданных OPF")
        try:
            opf_root = ET.fromstring(archive.read(opf_path))
        except (KeyError, ET.ParseError) as exc:
            raise BookImportError(
                "Не удалось прочитать метаданные EPUB"
            ) from exc

        title = _epub_title(opf_root)
        manifest: dict[str, tuple[str, str, str]] = {}
        for element in opf_root.iter():
            if _local_name(element.tag) != "item":
                continue
            item_id = element.get("id")
            href = element.get("href")
            if not item_id or not href:
                continue
            manifest[item_id] = (
                href,
                element.get("media-type") or "",
                element.get("properties") or "",
            )

        spine_ids = [
            element.get("idref")
            for element in opf_root.iter()
            if _local_name(element.tag) == "itemref" and element.get("idref")
        ]
        base_dir = posixpath.dirname(opf_path)
        documents: list[str] = []
        seen: set[str] = set()
        for item_id in spine_ids:
            item = manifest.get(item_id)
            if item is None:
                continue
            href, media_type, properties = item
            if "nav" in properties.split():
                continue
            is_html = media_type in _EPUB_HTML_TYPES or href.lower().endswith(
                (".xhtml", ".html", ".htm")
            )
            if not is_html:
                continue
            path = posixpath.normpath(posixpath.join(base_dir, href))
            if path in names and path not in seen:
                seen.add(path)
                documents.append(path)

        if not documents:
            documents = sorted(
                name
                for name in names
                if name.lower().endswith((".xhtml", ".html", ".htm"))
                and not name.lower().startswith("meta-inf/")
            )

        paragraphs: list[str] = []
        for path in documents:
            try:
                content = archive.read(path)
            except KeyError:
                continue
            paragraphs.extend(_epub_document_paragraphs(content))
        return title, paragraphs


def _epub_opf_path(archive: zipfile.ZipFile, names: set[str]) -> Optional[str]:
    container_path = "META-INF/container.xml"
    if container_path in names:
        try:
            root = ET.fromstring(archive.read(container_path))
        except (KeyError, ET.ParseError):
            root = None
        if root is not None:
            for element in root.iter():
                if _local_name(element.tag) != "rootfile":
                    continue
                path = element.get("full-path")
                if path and path in names:
                    return path
    for name in sorted(names):
        if name.lower().endswith(".opf"):
            return name
    return None


def _epub_title(root: ET.Element) -> Optional[str]:
    for element in root.iter():
        if _local_name(element.tag) != "metadata":
            continue
        for child in element.iter():
            if _local_name(child.tag) == "title":
                title = _inline_text(child)
                if title:
                    return title
    return None


def _epub_document_paragraphs(content: bytes) -> list[str]:
    soup = BeautifulSoup(content, "html.parser")
    for tag in soup(["script", "style", "nav"]):
        tag.decompose()
    body = soup.body or soup

    paragraphs: list[str] = []
    for tag in body.find_all(sorted(_EPUB_BLOCK_TAGS)):
        if any(
            getattr(parent, "name", None) in _EPUB_BLOCK_TAGS
            for parent in tag.parents
        ):
            continue
        text = re.sub(r"\s+", " ", tag.get_text(" ", strip=True)).strip()
        if text:
            paragraphs.append(text)
    if paragraphs:
        return paragraphs

    text = body.get_text("\n", strip=True)
    return [line.strip() for line in text.splitlines() if line.strip()]
