"""Ovozni matnga aylantirish (Gemini audio). Telefondagi ovoz tanishdan ancha aniq: o'zbekcha, ingliz va rus
so'zlari aralash gaplarda ham ishlaydi. Ilova nomlari so'rovga qo'shiladi, shuning uchun \"Telegram\", \"YouTube\"
kabi nomlar to'g'ri yoziladi. Natija oddiy matn: u AI'ga va buyruq tahlilchisiga o'zingiz yozgandek boradi."""
from __future__ import annotations

import base64
import logging
import re
from typing import Iterable

import requests

log = logging.getLogger("furqon.stt")

MAX_AUDIO_BYTES = 2_500_000          # 16 kHz mono ~ 75 soniya
ALLOWED_MIME = {"audio/wav", "audio/mp3", "audio/mpeg", "audio/aac", "audio/ogg", "audio/flac", "audio/mp4", "audio/webm"}


class SttError(Exception):
    def __init__(self, kind: str, message: str = ""):
        super().__init__(f"{kind}: {message}" if message else kind)
        self.kind = kind


def build_prompt(hints: Iterable[str]) -> str:
    names = []
    for h in hints:
        h = " ".join(str(h).split())
        if h and h not in names:
            names.append(h)
    p = ("Bu telefon yordamchisiga aytilgan qisqa ovozli buyruq yoki savol (asosan o'zbek tilida, ba'zan ingliz yoki rus "
         "so'zlari aralashadi). Eshitganingni so'zma-so'z, o'zbek lotin yozuvida (o', g', sh, ch) yoz. Ingliz va rus "
         "so'zlarini, ilova nomlarini o'z imlosida yoz. Ilova ochish buyrug'i bo'lsa, ilova nomini quyidagi ro'yxatdagi "
         "aniq yozuvda yoz. ")
    if names:
        p += "Foydalanuvchining ilovalari: " + ", ".join(names[:40]) + ". "
    p += ("Faqat aytilgan matnni qaytar: tarjima, izoh, tirnoq yo'q, oxiriga nuqta qo'yma. "
          "Hech narsa eshitilmasa yoki gap tushunarsiz bo'lsa, bo'sh javob qaytar.")
    return p


def clean(text: str) -> str:
    t = (text or "").strip()
    t = re.sub(r"^(?:transkripsiya|transcript|matn)\s*[:\-]\s*", "", t, flags=re.I)
    t = t.lstrip(" \t\r\n\"'`«»“”").rstrip(" \t\r\n\"'`«»“”.,!?;:…")
    return " ".join(t.split())


def native_url(base_url: str, model: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/openai"):
        base = base[: -len("/openai")]
    return f"{base}/models/{model}:generateContent"


def _extract(data: dict) -> str:
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError):
        return ""
    return "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict) and not p.get("thought"))


def transcribe(providers, audio: bytes, mime: str = "audio/wav", hints: Iterable[str] = (),
               session=None, timeout: float = 25.0) -> tuple[str, str]:
    """(matn, model). Matn bo'sh bo'lishi mumkin (gap eshitilmadi). Xatoda SttError."""
    if not audio or len(audio) > MAX_AUDIO_BYTES:
        raise SttError("bad_audio")
    if mime not in ALLOWED_MIME:
        mime = "audio/wav"
    gem = [p for p in providers if p.name == "gemini" and p.has_key]
    if not gem:
        raise SttError("no_stt", "Gemini kaliti yo'q")
    p = gem[0]
    models: list[str] = []
    for tier in ("stt", "smart", "fast"):
        m = p.models.get(tier)
        if m and m not in models:
            models.append(m)
    if not models:
        raise SttError("no_stt", "Gemini modeli yo'q")
    body = {
        "contents": [{"parts": [{"text": build_prompt(hints)},
                                {"inline_data": {"mime_type": mime, "data": base64.b64encode(audio).decode("ascii")}}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 1024},
    }
    sess = session or requests.Session()
    headers = {"x-goog-api-key": p.key, "Content-Type": "application/json"}
    last: SttError | None = None
    for m in models:
        try:
            r = sess.post(native_url(p.base_url, m), json=body, headers=headers, timeout=max(5.0, timeout))
        except requests.RequestException as e:
            last = SttError("network", type(e).__name__)
            break
        if r.status_code == 200:
            try:
                data = r.json()
            except ValueError:
                last = SttError("bad_reply")
                continue
            return clean(_extract(data)), m
        log.warning("STT xato gemini/%s: HTTP %s", m, r.status_code)
        last = SttError("rate_limit" if r.status_code == 429 else "model" if r.status_code in (400, 404) else "server",
                        f"HTTP {r.status_code}")
        if r.status_code in (401, 403):
            raise SttError("key", f"HTTP {r.status_code}")
    raise last or SttError("server")
