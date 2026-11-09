"""Telegram Bot API uchun yupqa va ishonchli o'ram (faqat requests)."""
from __future__ import annotations

import logging
import time
from typing import Any

import requests

log = logging.getLogger("furqon.telegram")

MAX_LEN = 4096


class TelegramError(Exception):
    def __init__(self, message: str, code: int | None = None, retry_after: int | None = None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


def split_text(text: str, limit: int = MAX_LEN) -> list[str]:
    """Uzun matnni qator chegarasida bo'laklarga ajratadi."""
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    cur = ""
    for line in text.split("\n"):
        while len(line) > limit:
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:limit])
            line = line[limit:]
        if len(cur) + len(line) + 1 > limit:
            parts.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        parts.append(cur)
    return parts


class TelegramAPI:
    def __init__(self, token: str, session: requests.Session | None = None, base: str = "https://api.telegram.org"):
        self._token = token
        self._base = base.rstrip("/")
        self._s = session or requests.Session()

    def _url(self, method: str) -> str:
        return f"{self._base}/bot{self._token}/{method}"

    def call(self, method: str, http_timeout: float = 15, **params: Any) -> Any:
        try:
            r = self._s.post(self._url(method), json=params, timeout=http_timeout)
        except requests.RequestException as e:
            # tokenni xabarga qo'shmaymiz
            raise TelegramError(f"{method}: tarmoq xatosi ({type(e).__name__})") from None
        try:
            data = r.json()
        except ValueError:
            raise TelegramError(f"{method}: JSON emas (HTTP {r.status_code})", code=r.status_code) from None
        if not data.get("ok"):
            retry = (data.get("parameters") or {}).get("retry_after")
            raise TelegramError(
                f"{method}: {data.get('description', 'noma`lum xato')}",
                code=data.get("error_code"),
                retry_after=retry,
            )
        return data["result"]

    # ---- qulay metodlar ----
    def get_me(self) -> dict:
        return self.call("getMe")

    def get_updates(self, offset: int | None, timeout: int = 30) -> list[dict]:
        params: dict[str, Any] = {"timeout": timeout, "allowed_updates": ["message", "edited_message", "callback_query"]}
        if offset is not None:
            params["offset"] = offset
        return self.call("getUpdates", http_timeout=timeout + 10, **params)

    def delete_webhook(self) -> None:
        self.call("deleteWebhook", drop_pending_updates=False)

    def send_chat_action(self, chat_id: int, action: str = "typing") -> None:
        try:
            self.call("sendChatAction", http_timeout=5, chat_id=chat_id, action=action)
        except TelegramError:
            pass  # muhim emas

    def download_file(self, file_id: str, max_bytes: int = 4_000_000) -> bytes:
        """Telegram faylini yuklab oladi. Katta bo'lsa TelegramError."""
        info = self.call("getFile", file_id=file_id)
        if (info.get("file_size") or 0) > max_bytes:
            raise TelegramError("fayl juda katta")
        try:
            r = self._s.get(f"{self._base}/file/bot{self._token}/{info['file_path']}", timeout=30)
        except requests.RequestException as e:
            raise TelegramError(f"fayl yuklanmadi ({type(e).__name__})") from None
        if r.status_code != 200:
            raise TelegramError(f"fayl yuklanmadi (HTTP {r.status_code})")
        if len(r.content) > max_bytes:
            raise TelegramError("fayl juda katta")
        return r.content

    def send_message(self, chat_id: int, text: str, **extra: Any) -> list[dict]:
        sent = []
        chunks = split_text(text)
        markup = extra.pop("reply_markup", None)  # tugmalar faqat oxirgi bo'lakda
        for i, chunk in enumerate(chunks):
            kw = dict(extra)
            if markup is not None and i == len(chunks) - 1:
                kw["reply_markup"] = markup
            for attempt in range(3):
                try:
                    sent.append(self.call("sendMessage", chat_id=chat_id, text=chunk, **kw))
                    break
                except TelegramError as e:
                    if e.retry_after and attempt < 2:
                        time.sleep(min(e.retry_after, 30))
                        continue
                    raise
        return sent

    def clear_markup(self, chat_id: int, message_id: int) -> None:
        """Xabar ostidagi tugmalarni olib tashlaydi (baho berilgach)."""
        self.call("editMessageReplyMarkup", chat_id=chat_id, message_id=message_id, reply_markup={"inline_keyboard": []})

    def answer_callback_query(self, callback_id: str, text: str = "") -> None:
        self.call("answerCallbackQuery", callback_query_id=callback_id, text=text[:190])

    def send_photo(self, chat_id: int, data: bytes, caption: str = "") -> dict:
        """Rasmni multipart orqali yuboradi (JPEG/PNG)."""
        try:
            r = self._s.post(self._url("sendPhoto"), data={"chat_id": chat_id, "caption": caption[:900]},
                             files={"photo": ("screen.jpg", data)}, timeout=60)
        except requests.RequestException as e:
            raise TelegramError(f"sendPhoto: tarmoq xatosi ({type(e).__name__})") from None
        try:
            j = r.json()
        except ValueError:
            raise TelegramError(f"sendPhoto: JSON emas (HTTP {r.status_code})", code=r.status_code) from None
        if not j.get("ok"):
            raise TelegramError(f"sendPhoto: {j.get('description', 'xato')}", code=j.get("error_code"))
        return j["result"]

    def send_document(self, chat_id: int, filename: str, data: bytes, caption: str = "") -> dict:
        """Faylni multipart orqali yuboradi."""
        try:
            r = self._s.post(self._url("sendDocument"), data={"chat_id": chat_id, "caption": caption[:900]},
                             files={"document": (filename, data)}, timeout=60)
        except requests.RequestException as e:
            raise TelegramError(f"sendDocument: tarmoq xatosi ({type(e).__name__})") from None
        try:
            j = r.json()
        except ValueError:
            raise TelegramError(f"sendDocument: JSON emas (HTTP {r.status_code})", code=r.status_code) from None
        if not j.get("ok"):
            raise TelegramError(f"sendDocument: {j.get('description', 'xato')}", code=j.get("error_code"))
        return j["result"]
