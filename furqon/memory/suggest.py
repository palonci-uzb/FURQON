"""Almashtirish tavsiyasi: foydalanuvchi oddiy so'z ishlatgan joyda yodlayotgan lug'atini taklif qilish."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .store import MemoryStore, iso, parse_iso
from .textparse import find_phrase, tokens

UTC = timezone.utc
COOLDOWN = timedelta(hours=12)
MAX_PER_MESSAGE = 2
MIN_WORDS = 4


@dataclass
class Suggestion:
    vocab_id: int
    plain: str
    word: str
    meaning: str
    example: str

    def line(self) -> str:
        s = f"💡 \"{self.plain}\" o'rniga \"{self.word}\" ni ishlatib ko'r"
        if self.meaning:
            s += f" ({self.meaning})"
        if self.example:
            s += f"\n   Masalan: {self.example}"
        return s


def analyze(store: MemoryStore, text: str, now: datetime | None = None, apply: bool = True) -> list[Suggestion]:
    """Matnni tekshiradi.
    1) Yodlayotgan so'zning o'zi ishlatilgan bo'lsa: ishlatilganlik hisobi oshadi (progress).
    2) Uning 'plain' (oddiy) muqobili ishlatilgan bo'lsa: tavsiya qaytaradi (12 soat cooldown, ko'pi bilan 2 ta).
    apply=False bo'lsa bazaga yozmaydi."""
    now = now or datetime.now(UTC)
    toks = tokens(text)
    if len(toks) < MIN_WORDS:
        return []
    out: list[Suggestion] = []
    for r in store.db.query("SELECT * FROM vocab ORDER BY id DESC"):
        if find_phrase(toks, r["word"]):
            if apply:
                store.note_used(r["id"], now)
            continue                     # so'zning o'zini ishlatgan: tavsiya kerak emas
        if len(out) >= MAX_PER_MESSAGE or not r["meaning"]:
            continue
        if r["last_suggest"] and now - parse_iso(r["last_suggest"]) < COOLDOWN:
            continue
        for p in json.loads(r["plain"] or "[]"):
            if find_phrase(toks, p):
                out.append(Suggestion(r["id"], p, r["word"], r["meaning"], r["example"]))
                break
    # bir xil oddiy so'z ikki marta taklif qilinmasin
    seen, uniq = set(), []
    for s in out:
        if s.plain.lower() not in seen:
            seen.add(s.plain.lower())
            uniq.append(s)
    if apply:
        for s in uniq:
            store.note_suggested(s.vocab_id, now)
    return uniq
