"""HTTP-клиент к внутреннему API Language Helper.

Бот не обращается к базе напрямую: все данные идут через API, поэтому
модели и миграции остаются в одном месте.
"""

from typing import Any, Optional

import httpx


class ApiError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(f"{status_code}: {detail}")
        self.status_code = status_code
        self.detail = detail


class ApiClient:
    def __init__(self, base_url: str, bot_token: str, timeout: float = 30.0):
        self._base_url = base_url
        self._headers = {"X-Bot-Token": bot_token}
        self._timeout = timeout

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json: Optional[dict[str, Any]] = None,
    ) -> Any:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.request(
                method,
                f"{self._base_url}{path}",
                params=params,
                json=json,
                headers=self._headers,
            )
        if response.status_code >= 400:
            detail = response.text
            try:
                detail = response.json().get("detail", detail)
            except ValueError:
                pass
            raise ApiError(response.status_code, str(detail))
        if not response.content:
            return None
        return response.json()

    async def confirm_link(
        self,
        code: str,
        telegram_user_id: int,
        username: Optional[str],
        first_name: Optional[str],
        last_name: Optional[str],
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/telegram/link/confirm",
            json={
                "code": code,
                "telegram_user_id": telegram_user_id,
                "username": username,
                "first_name": first_name,
                "last_name": last_name,
            },
        )

    async def unlink(self, telegram_user_id: int) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/telegram/unlink",
            json={"telegram_user_id": telegram_user_id},
        )

    async def context(self, telegram_user_id: int) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/api/telegram/context",
            params={"telegram_user_id": telegram_user_id},
        )

    async def import_book(
        self,
        telegram_user_id: int,
        filename: str,
        content: bytes,
        book_name: Optional[str] = None,
    ) -> dict[str, Any]:
        data = {"telegram_user_id": str(telegram_user_id)}
        if book_name:
            data["book_name"] = book_name
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{self._base_url}/api/telegram/book/import",
                data=data,
                files={"file": (filename, content)},
                headers=self._headers,
            )
        if response.status_code >= 400:
            detail = response.text
            try:
                detail = response.json().get("detail", detail)
            except ValueError:
                pass
            raise ApiError(response.status_code, str(detail))
        if not response.content:
            return {}
        return response.json()

    async def delete_book(
        self, telegram_user_id: int, book_id: int
    ) -> dict[str, Any]:
        return await self._request(
            "DELETE",
            f"/api/telegram/book/{book_id}",
            params={"telegram_user_id": telegram_user_id},
        )

    async def paragraph(
        self, telegram_user_id: int, book_id: int, paragraph: int
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/api/telegram/book/{book_id}/paragraph/{paragraph}",
            params={"telegram_user_id": telegram_user_id},
        )

    async def save_position(
        self, telegram_user_id: int, book_id: int, paragraph: int
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/telegram/book/position",
            json={
                "telegram_user_id": telegram_user_id,
                "book_id": book_id,
                "paragraph": paragraph,
            },
        )

    async def translate_paragraph(
        self, telegram_user_id: int, book_id: int, paragraph: int
    ) -> dict[int, str]:
        """Догружает переводы предложений абзаца (кэш на стороне API)."""
        data = await self._request(
            "POST",
            f"/api/telegram/book/{book_id}/paragraph/{paragraph}/translations",
            json={"telegram_user_id": telegram_user_id},
        )
        translations = (data or {}).get("translations") or {}
        return {int(key): value for key, value in translations.items()}

    async def sentence_audio(
        self, telegram_user_id: int, sentence_id: int, lang: str = "en"
    ) -> bytes:
        """MP3 одного предложения (на стороне API кэшируется в БД)."""
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{self._base_url}/api/telegram/sentence/audio",
                json={
                    "telegram_user_id": telegram_user_id,
                    "sentence_id": sentence_id,
                    "lang": lang,
                },
                headers=self._headers,
            )
        if response.status_code >= 400:
            raise ApiError(response.status_code, response.text)
        return response.content

    async def explain_sentence(
        self, telegram_user_id: int, sentence_id: int
    ) -> str:
        """LLM-разбор предложения (кэш на стороне API)."""
        data = await self._request(
            "POST",
            "/api/telegram/sentence/explain",
            json={
                "telegram_user_id": telegram_user_id,
                "sentence_id": sentence_id,
            },
        )
        return (data or {}).get("explanation") or ""

    async def structures(
        self,
        telegram_user_id: int,
        book_id: int,
        paragraph: int,
        model: Optional[str] = None,
    ) -> dict[str, Any]:
        """Синтаксический разбор предложений абзаца (spaCy, без LLM)."""
        payload: dict[str, Any] = {"telegram_user_id": telegram_user_id}
        if model:
            payload["model"] = model
        return await self._request(
            "POST",
            f"/api/telegram/book/{book_id}/paragraph/{paragraph}/structures",
            json=payload,
        )

    async def tts(self, text: str, lang: str = "en") -> bytes:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self._base_url}/api/telegram/tts",
                json={"text": text, "lang": lang},
                headers=self._headers,
            )
        if response.status_code >= 400:
            raise ApiError(response.status_code, response.text)
        return response.content
