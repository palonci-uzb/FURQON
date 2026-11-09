"""Ovozli xabar -> matn (Groq Whisper, bepul tarif). Faqat tanishuv: matn oddiy xabardek qayta ishlanadi.
Javob matn bo'lib qoladi (ovozli javob uchun bepul va ishonchli server TTS hozircha yo'q)."""
from __future__ import annotations

import logging

import requests

log = logging.getLogger("furqon.voice")
URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MODEL = "whisper-large-v3-turbo"
MAX_BYTES = 20 * 1024 * 1024
LANGS = ("auto", "uz", "en", "ru")


class VoiceError(Exception):
    pass


class Transcriber:
    def __init__(self, api_key: str, session=None, url: str = URL, model: str = MODEL):
        self.key, self.url, self.model = api_key, url, model
        self.session = session or requests.Session()

    @property
    def available(self) -> bool:
        return bool(self.key)

    def transcribe(self, audio: bytes, filename: str = "voice.ogg", language: str = "auto") -> str:
        if not self.key:
            raise VoiceError("GROQ_API_KEY yo'q")
        if not audio or len(audio) > MAX_BYTES:
            raise VoiceError("audio hajmi noto'g'ri")
        data = {"model": self.model, "response_format": "json", "temperature": "0"}
        if language in LANGS and language != "auto":
            data["language"] = language
        try:
            r = self.session.post(self.url, headers={"Authorization": f"Bearer {self.key}"}, data=data,
                                  files={"file": (filename, audio)}, timeout=60)
        except requests.RequestException as e:
            raise VoiceError(f"tarmoq xatosi ({type(e).__name__})") from None
        if r.status_code == 429:
            raise VoiceError("Groq limiti to'ldi, birozdan keyin urinib ko'ring")
        if r.status_code in (401, 403):
            raise VoiceError("Groq kaliti qabul qilinmadi")
        if r.status_code >= 400:
            raise VoiceError(f"Groq xatosi (HTTP {r.status_code})")
        try:
            text = str(r.json().get("text", "")).strip()
        except ValueError:
            raise VoiceError("Groq javobi JSON emas") from None
        return " ".join(text.split())[:3000]
