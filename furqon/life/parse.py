"""Tabiiy tildagi yozuvlarni (o'zbekcha/inglizcha) tuzilgan yozuvga aylantirish. Faqat aniq naqshlar."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

APOS = str.maketrans({"ʻ": "'", "ʼ": "'", "’": "'", "‘": "'", "`": "'", "´": "'"})

_NUM = r"(\d+(?:[.,]\d+)?)"
_H = r"(?:soat(?:ga|dan)?|s\b|hours?|hrs?|h\b)"
_M = r"(?:daqiqa(?:ga|dan)?|daq\b|min(?:ut(?:es?)?)?\b)"

SLEEP_WORDS = ("uxla", "uyqu", "slept", "sleep")
STUDY_WORDS = ("o'qidim", "oqidim", "o'qib", "dars qil", "ingliz", "ielts", "study", "studied", "lug'at", "vocab",
               "listening", "reading", "writing", "speaking", "mashq qildim ingliz")
WORKOUT_WORDS = ("sport", "mashq", "yugur", "zal", "workout", "gym", "jog", "yurdim", "suzdim", "turnik")
MOOD_WORDS = ("kayfiyat", "mood")
ENERGY_WORDS = ("energiya", "quvvat", "energy")
WATER_WORDS = ("suv", "water")
DONE_WORDS = ("qildim", "bajardim", "tugatdim", "o'qidim", "yozdim", "✅", "done", "finished", "completed")

LABEL = {"sleep": "uyqu", "study": "o'qish", "workout": "sport", "mood": "kayfiyat", "energy": "energiya",
         "water": "suv"}
UNIT = {"sleep": "soat", "study": "daqiqa", "workout": "daqiqa", "mood": "/5", "energy": "/5", "water": "ml"}


@dataclass
class Parsed:
    kind: str
    value: float
    note: str = ""

    def pretty(self) -> str:
        v = self.value
        if self.kind == "study" or self.kind == "workout":
            h, m = divmod(int(round(v)), 60)
            txt = (f"{h} soat " if h else "") + (f"{m} daqiqa" if m or not h else "")
            return f"{LABEL[self.kind]}: {txt.strip()}"
        if self.kind in ("mood", "energy"):
            return f"{LABEL[self.kind]}: {v:g}/5"
        if self.kind == "water":
            return f"suv: {v:g} ml"
        return f"{LABEL[self.kind]}: {v:g} {UNIT[self.kind]}"


def _f(s: str) -> float:
    return float(s.replace(",", "."))


def norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").translate(APOS).lower()).strip()


def parse_minutes(t: str) -> float | None:
    """'2 soat 30 daqiqa', '1.5 soat', '90 daqiqa', 'yarim soat' -> daqiqa."""
    if "yarim soat" in t:
        return 30.0
    total, found = 0.0, False
    for m in re.finditer(_NUM + r"\s*" + _H, t):
        total += _f(m.group(1)) * 60
        found = True
    for m in re.finditer(_NUM + r"\s*" + _M, t):
        total += _f(m.group(1))
        found = True
    return total if found and 0 < total <= 24 * 60 else None


def parse_day(t: str, today: date) -> date:
    if re.search(r"\bkecha\b|\byesterday\b", t) and not re.search(r"\bkechqurun\b", t):
        return today - timedelta(days=1)
    return today


def _has(t: str, words) -> bool:
    return any(w in t for w in words)


def _scale(t: str, words) -> float | None:
    """'kayfiyat 4', 'kayfiyatim 4/5', 'mood: 3' -> 1..5"""
    for w in words:
        m = re.search(re.escape(w) + r"\w*\s*[:=\-]?\s*(\d)(?:\s*/\s*5)?\b", t)
        if m and 1 <= int(m.group(1)) <= 5:
            return float(m.group(1))
    return None


def parse_log(text: str, today: date) -> tuple[list[Parsed], date]:
    """Matndan yozuvlar ro'yxati va sana. Bo'sh ro'yxat: tanilmadi.
    Savol (?) bilan tugasa hech narsa yozmaydi."""
    t = norm_text(text)
    day = parse_day(t, today)
    if not t or t.endswith("?") or len(t) > 400:
        return [], day
    out: list[Parsed] = []

    mood = _scale(t, MOOD_WORDS)
    if mood:
        out.append(Parsed("mood", mood))
    energy = _scale(t, ENERGY_WORDS)
    if energy:
        out.append(Parsed("energy", energy))

    for clause in re.split(r"\s*(?:,|;|\bva\b|\band\b|\bhamda\b)\s*", t):
        mins = parse_minutes(clause)
        if mins is not None:
            if _has(clause, SLEEP_WORDS):
                h = mins / 60
                if 0 < h <= 16:
                    out.append(Parsed("sleep", round(h, 2)))
            elif _has(clause, WORKOUT_WORDS):
                out.append(Parsed("workout", mins))
            elif _has(clause, STUDY_WORDS):
                out.append(Parsed("study", mins))
        elif _has(clause, SLEEP_WORDS):
            m = re.search(r"(?:uxla\w*|uyqu\w*|slept|sleep)\D{0,15}" + _NUM + r"\b(?!\s*[:/])", clause) or \
                re.search(_NUM + r"\s*(?:soat)?\s*(?:uxla\w*|uyqu\w*)", clause)
            if m and 0 < _f(m.group(1)) <= 16:
                out.append(Parsed("sleep", _f(m.group(1))))

    if _has(t, WATER_WORDS):
        m = re.search(_NUM + r"\s*(?:l\b|litr)", t)
        g = re.search(_NUM + r"\s*stakan", t)
        ml = None
        if m:
            ml = _f(m.group(1)) * 1000
        elif g:
            ml = _f(g.group(1)) * 250
        if ml and 0 < ml <= 10000:
            out.append(Parsed("water", ml))
    return out, day


def is_pure_log(text: str, parsed: list[Parsed]) -> bool:
    """Xabar faqat yozuvdan iboratmi (qisqa)? Shunda AI'ga yubormasdan tasdiq beramiz."""
    return bool(parsed) and len(norm_text(text)) <= 70


def mentions_done(text: str) -> bool:
    t = norm_text(text)
    return not t.endswith("?") and any(w in t for w in DONE_WORDS)
