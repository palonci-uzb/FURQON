"""Joriy xabar uslubini sezib, javob ohangini shunga moslaydi (xotirasiz, har xabarda yangidan).
«brooo juda zo'r g'oya 😎🔥» yozsangiz FURQON ham shunday jonli javob beradi, «Assalomu alaykum, iltimos...» yozsangiz tinchroq."""
from __future__ import annotations

import re

_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
_SLANG = re.compile(r"\b(?:bro+|brat\w*|aka+|ukam|dostim|oka+|vooy+|ov+v+|ayyy+|zo'r+|zor+|kuchli|ajoyib|mast|ketdik|"
                    r"qoyil|lol|haha+|ahah+|hehe+|xaxa+|jin\w*|bomba)\b", re.I)
_FORMAL = re.compile(r"\b(?:iltimos|marhamat|hurmatli|rahmat|assalomu|siz(?:ga|ni|dan)?|ayting|bering)\b", re.I)
_STRETCH = re.compile(r"(.)\1{2,}")


def analyze(text: str) -> dict:
    t = (text or "").strip()
    words = t.split()
    return {
        "emoji": len(_EMOJI.findall(t)),
        "slang": len(_SLANG.findall(t)) + len(_STRETCH.findall(t)),
        "excl": t.count("!"),
        "formal": len(_FORMAL.findall(t)),
        "words": len(words),
        "caps": sum(1 for w in words if len(w) > 2 and w.isupper()),
    }


def mirror_line(text: str) -> str:
    """Bitta qator ko'rsatma (bo'sh bo'lsa, maxsus moslashish kerak emas)."""
    t = (text or "").strip()
    if not t or t.startswith("/"):
        return ""
    a = analyze(t)
    hype = a["emoji"] >= 1 or a["slang"] >= 1 or a["excl"] >= 2 or a["caps"] >= 1
    if hype:
        extra = " Emoji ishlat (😎🔥💪 kabi), qisqa va jonli yoz." if a["emoji"] or a["slang"] else " Jonli yoz."
        return ("Hozirgi xabar uslubi: norasmiy, hayajonli. Do'stdek, xuddi shu ruhda javob ber (egang «brooo» desa, sen ham "
                "iliq va quvnoq javob ber: g'oya yoqsa ochiq ayt, yoqmasa ham do'stona ayt)." + extra)
    if a["formal"] >= 2:
        return "Hozirgi xabar uslubi: rasmiyroq, hurmatli. Xotirjam va aniq javob ber, emojisiz yoki juda kam."
    if a["words"] <= 3:
        return "Hozirgi xabar juda qisqa: javob ham qisqa bo'lsin (1-3 jumla), keyin kerak bo'lsa bitta savol ber."
    return ""
