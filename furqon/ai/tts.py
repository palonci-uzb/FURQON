"""Matn -> ovoz (o'zbekcha). Microsoft Edge neyron ovozlari (edge-tts), bepul, kalit shart emas.
Ilova telefonida o'zbekcha TTS bo'lmasa ham Furqon gapira oladi: server MP3 qaytaradi."""
from __future__ import annotations

import asyncio
import logging
import os

log = logging.getLogger("furqon.tts")

VOICES = {"uz": "uz-UZ-MadinaNeural", "uz_male": "uz-UZ-SardorNeural",
          "ru": "ru-RU-SvetlanaNeural", "en": "en-US-JennyNeural"}
MAX_CHARS = 1500
MAX_BYTES = 3_000_000


class TtsError(Exception):
    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


def default_voice() -> str:
    return (os.getenv("TTS_VOICE") or VOICES["uz"]).strip()


async def _synth(text: str, voice: str, rate: str) -> bytes:
    import edge_tts  # kech import: paket bo'lmasa server baribir ishga tushadi
    out = bytearray()
    async for chunk in edge_tts.Communicate(text, voice, rate=rate).stream():
        if chunk.get("type") == "audio":
            out += chunk["data"]
            if len(out) > MAX_BYTES:
                raise TtsError("too_big")
    return bytes(out)


def synthesize(text: str, voice: str | None = None, rate: str = "+0%", timeout: float = 25.0) -> bytes:
    text = " ".join((text or "").split())
    if not text:
        raise TtsError("bad_text")
    text = text[:MAX_CHARS]
    voice = voice or default_voice()
    try:
        audio = asyncio.run(asyncio.wait_for(_synth(text, voice, rate), timeout))
    except TtsError:
        raise
    except ImportError:
        raise TtsError("no_tts") from None
    except asyncio.TimeoutError:
        raise TtsError("timeout") from None
    except Exception as e:  # noqa: BLE001
        log.warning("TTS xatosi: %s", type(e).__name__)
        raise TtsError("upstream") from None
    if not audio:
        raise TtsError("empty")
    return audio
