"""Пользовательские файлы и папки, хранящиеся в БД."""

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from db import models, users

MAX_NAME_LENGTH = 255


def _item_to_dict(item: models.UserFile) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "is_folder": bool(item.is_folder),
        "parent_id": item.parent_id,
        "size": item.size,
        "mime_type": item.mime_type,
        "created_at": item.created_at,
    }


def _normalize_folder_name(name: str) -> str:
    value = (name or "").strip()
    if not value or value in (".", ".."):
        raise ValueError("Folder name is required")
    if "/" in value or "\\" in value or "\x00" in value:
        raise ValueError("Folder name cannot contain slashes")
    if len(value) > MAX_NAME_LENGTH:
        raise ValueError(f"Folder name is too long (max {MAX_NAME_LENGTH})")
    return value


def _normalize_file_name(name: str) -> str:
    value = (name or "").replace("\\", "/").split("/")[-1].strip()
    if not value or value in (".", ".."):
        value = "file"
    if "\x00" in value:
        value = value.replace("\x00", "")
    if len(value) > MAX_NAME_LENGTH:
        value = value[:MAX_NAME_LENGTH]
    return value


async def _get_user_id(db: AsyncSession, user_name: str) -> int:
    user_id = await users.aget_user_id(db, user_name)
    if user_id is None:
        raise ValueError("User not found")
    return user_id


async def _get_owned_folder(
    db: AsyncSession, user_id: int, folder_id: int | None
) -> models.UserFile | None:
    if folder_id is None:
        return None
    res = await db.execute(
        select(models.UserFile).where(
            models.UserFile.id == folder_id,
            models.UserFile.user_id == user_id,
        )
    )
    folder = res.scalar_one_or_none()
    if folder is None or not folder.is_folder:
        return None
    return folder


async def _breadcrumbs(
    db: AsyncSession, user_id: int, folder: models.UserFile | None
) -> list[dict]:
    crumbs: list[dict] = []
    seen: set[int] = set()
    current = folder
    while current is not None and current.id not in seen:
        seen.add(current.id)
        crumbs.append(_item_to_dict(current))
        if current.parent_id is None:
            break
        res = await db.execute(
            select(models.UserFile).where(
                models.UserFile.id == current.parent_id,
                models.UserFile.user_id == user_id,
            )
        )
        current = res.scalar_one_or_none()
    crumbs.reverse()
    return crumbs


async def list_items(
    db: AsyncSession, user_name: str, folder_id: int | None
) -> dict | None:
    user_id = await _get_user_id(db, user_name)
    folder = await _get_owned_folder(db, user_id, folder_id)
    if folder_id is not None and folder is None:
        return None

    query = select(models.UserFile).where(models.UserFile.user_id == user_id)
    if folder_id is None:
        query = query.where(models.UserFile.parent_id.is_(None))
    else:
        query = query.where(models.UserFile.parent_id == folder_id)
    query = query.order_by(
        models.UserFile.is_folder.desc(), func.lower(models.UserFile.name)
    )
    res = await db.execute(query)
    items = [_item_to_dict(item) for item in res.scalars().all()]
    return {
        "folder_id": folder_id,
        "breadcrumbs": await _breadcrumbs(db, user_id, folder),
        "items": items,
    }


async def _name_exists(
    db: AsyncSession,
    user_id: int,
    parent_id: int | None,
    name: str,
    *,
    is_folder: bool | None = None,
) -> bool:
    query = select(models.UserFile.id).where(
        models.UserFile.user_id == user_id,
        models.UserFile.name == name,
    )
    if parent_id is None:
        query = query.where(models.UserFile.parent_id.is_(None))
    else:
        query = query.where(models.UserFile.parent_id == parent_id)
    if is_folder is not None:
        query = query.where(models.UserFile.is_folder.is_(is_folder))
    res = await db.execute(query.limit(1))
    return res.scalar_one_or_none() is not None


async def _unique_file_name(
    db: AsyncSession, user_id: int, parent_id: int | None, name: str
) -> str:
    if not await _name_exists(db, user_id, parent_id, name):
        return name
    if "." in name and not name.startswith("."):
        stem, ext = name.rsplit(".", 1)
        ext = f".{ext}"
    else:
        stem, ext = name, ""
    for index in range(1, 10000):
        candidate = f"{stem} ({index}){ext}"
        if len(candidate) > MAX_NAME_LENGTH:
            keep = MAX_NAME_LENGTH - len(f" ({index}){ext}")
            candidate = f"{stem[: max(keep, 1)]} ({index}){ext}"
        if not await _name_exists(db, user_id, parent_id, candidate):
            return candidate
    return name


async def create_folder(
    db: AsyncSession, user_name: str, name: str, parent_id: int | None
) -> dict:
    user_id = await _get_user_id(db, user_name)
    folder_name = _normalize_folder_name(name)
    parent = await _get_owned_folder(db, user_id, parent_id)
    if parent_id is not None and parent is None:
        raise ValueError("Parent folder not found")
    if await _name_exists(db, user_id, parent_id, folder_name, is_folder=True):
        raise ValueError("A folder with this name already exists")
    folder = models.UserFile(
        user_id=user_id,
        parent_id=parent_id,
        name=folder_name,
        is_folder=True,
    )
    db.add(folder)
    await db.flush()
    await db.refresh(folder)
    return _item_to_dict(folder)


async def save_file(
    db: AsyncSession,
    user_name: str,
    parent_id: int | None,
    filename: str,
    content: bytes,
    mime_type: str | None,
) -> dict:
    user_id = await _get_user_id(db, user_name)
    parent = await _get_owned_folder(db, user_id, parent_id)
    if parent_id is not None and parent is None:
        raise ValueError("Parent folder not found")
    name = _normalize_file_name(filename)
    name = await _unique_file_name(db, user_id, parent_id, name)
    item = models.UserFile(
        user_id=user_id,
        parent_id=parent_id,
        name=name,
        is_folder=False,
        content=content,
        size=len(content),
        mime_type=mime_type or "application/octet-stream",
    )
    db.add(item)
    await db.flush()
    await db.refresh(item)
    return _item_to_dict(item)


async def get_file_for_download(
    db: AsyncSession, user_name: str, file_id: int
) -> tuple[str, bytes, str] | None:
    user_id = await _get_user_id(db, user_name)
    res = await db.execute(
        select(
            models.UserFile.name,
            models.UserFile.content,
            models.UserFile.mime_type,
        ).where(
            models.UserFile.id == file_id,
            models.UserFile.user_id == user_id,
            models.UserFile.is_folder.is_(False),
        )
    )
    row = res.first()
    if row is None:
        return None
    name, content, mime_type = row
    return name, content or b"", mime_type or "application/octet-stream"


async def delete_item(db: AsyncSession, user_name: str, item_id: int) -> bool:
    user_id = await _get_user_id(db, user_name)
    res = await db.execute(
        select(models.UserFile).where(
            models.UserFile.id == item_id,
            models.UserFile.user_id == user_id,
        )
    )
    item = res.scalar_one_or_none()
    if item is None:
        return False

    ids_to_delete = [item.id]
    frontier = [item.id]
    while frontier:
        children_res = await db.execute(
            select(models.UserFile.id).where(
                models.UserFile.user_id == user_id,
                models.UserFile.parent_id.in_(frontier),
            )
        )
        children = [row[0] for row in children_res.all()]
        if not children:
            break
        ids_to_delete.extend(children)
        frontier = children

    await db.execute(
        delete(models.UserFile).where(
            models.UserFile.user_id == user_id,
            models.UserFile.id.in_(ids_to_delete),
        )
    )
    return True
