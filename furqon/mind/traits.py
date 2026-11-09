"""Xarakter o'lchamlari. Har biri 0..1 oralig'ida, 0.5 = neytral. Qiymatlar FOYDALANUVCHIDAN o'rganiladi:
aniq iltimoslar (kuchli signal), 👍/👎 tugmalari (kuchli) va yozish uslubi (juda kuchsiz, to'planib boradi).
Bu model og'irliklarini o'zgartirish EMAS: saqlangan sozlamalar bo'lib, har javobda ko'rsatma sifatida beriladi.
Halollik va aniqlik o'zgarmas yadro: xarakter ularga tegmaydi."""
from __future__ import annotations

import re

NEUTRAL = 0.5
# kalit: (past tomon, yuqori tomon)
TRAITS = {
    "brevity": ("batafsil", "qisqa"),
    "detail": ("yuzaki", "chuqur tushuntirish"),
    "formality": ("norasmiy", "rasmiy"),
    "warmth": ("quruq/faktga yo'nalgan", "iliq"),
    "directness": ("yumshoq", "to'g'ri va ochiq"),
    "humor": ("jiddiy", "hazilkash"),
    "energy": ("sokin", "baquvvat"),
    "emoji": ("emojisiz", "emojili"),
    "english": ("asosan o'zbekcha", "ingliz atamalari aralash"),
}
HI, LO = 0.65, 0.35
MIN_EVIDENCE = 1.0
STRONG, WEAK = 3.0, 0.25

LINES = {
    "brevity": ("Batafsil, bosqichma-bosqich yoz.", "Juda qisqa yoz (2-4 jumla), kirish va takrorsiz."),
    "detail": ("Tushuntirishni qisqa tut, faqat asosini ayt.", "Sababini ham tushuntir, misol keltir."),
    "formality": ("Norasmiy, do'stona tilda gapir.", "Rasmiyroq, hurmatli ohangda gapir."),
    "warmth": ("Quruq va faktlarga yo'naltirilgan bo'l, hissiy gaplarsiz.", "Iliq va qo'llab-quvvatlovchi bo'l."),
    "directness": ("Tanqidni yumshoq, taklif shaklida ayt.",
                   "Kamchiliklarni yashirmay, ochiq va to'g'ri ayt (hurmat bilan)."),
    "humor": ("Hazilsiz, jiddiy bo'l.", "Vaqti-vaqti bilan yengil hazil qil."),
    "energy": ("Sokin, vazmin ohangda gapir.", "Motivatsiya baquvvat, harakatga chorlovchi bo'lsin."),
    "emoji": ("Emoji ishlatma.", "1-2 ta emoji ishlatish mumkin."),
    "english": ("Asosan o'zbekcha gapir.", "IELTS/ingliz atamalarini ko'proq aralashtir."),
}

# Aniq iltimoslar: (regex, trait, delta)
_EXPLICIT = [
    (r"\bqisqa(?:roq)?\s*(?:yoz|gapir|qil|javob)|\bqisqaroq\b|\bchuzma\b|\bgapni\s+cho'zma", "brevity", +0.25),
    (r"\bbatafsil|\bto'liqroq|\bkengroq\s+(?:yoz|tushuntir)|\bhammasini\s+yoz", "brevity", -0.25),
    (r"\btushuntirib\s+ber|\bchuqurroq|\bsababini\s+(?:ayt|tushuntir)|\bnega\s+shunday\s+ekanini", "detail", +0.2),
    (r"\bshunchaki\s+javobni\s+ayt|\btushuntirma\b|\bfaqat\s+javob", "detail", -0.2),
    (r"\boddiyroq\s+gapir|\bnorasmiy|\bdo'stdek|\bsen\s+deb\s+gapir", "formality", -0.25),
    (r"\brasmiyroq|\bsiz\s+deb\s+gapir|\brasmiy\s+(?:yoz|gapir)", "formality", +0.25),
    (r"\bto'g'risini\s+ayt|\bqattiq(?:roq)?\s+gapir|\byumshatma|\bochiq\s+ayt|\btanqid\s+qil", "directness", +0.25),
    (r"\byumshoqroq|\byumshoq\s+gapir|\bqattiq\s+gapirma|\bkamroq\s+tanqid", "directness", -0.25),
    (r"\bhazil\s+qil\b|\bhazilroq|\bkulgili", "humor", +0.25),
    (r"\bhazil\s+qilma|\bjiddiyroq|\bhazilsiz", "humor", -0.25),
    (r"\bqo'llab-quvvatla|\bdalda\s+ber|\bsamimiyroq|\biliqroq", "warmth", +0.2),
    (r"\bquruqroq|\bfaqat\s+fakt|\bhis-tuyg'usiz", "warmth", -0.2),
    (r"\bmotivatsiya\s+ber|\bruhlantir|\bkuch\s+ber|\bbaquvvat", "energy", +0.25),
    (r"\btinchroq|\bvazmin|\bmotivatsiya\s+kerak\s+emas", "energy", -0.25),
    (r"\bemoji\s+(?:ishlat\b|qo'sh|bilan)|\bemojilar\s+bilan", "emoji", +0.3),
    (r"\bemoji\s+(?:ishlatma|kerak\s+emas)|\bemojisiz", "emoji", -0.3),
    (r"\binglizcha\s+aralashtir|\bingliz\s+tilida\s+ko'proq|\bko'proq\s+inglizcha", "english", +0.25),
    (r"\bo'zbekcha\s+gapir|\binglizcha\s+aralashtirma|\bfaqat\s+o'zbekcha", "english", -0.25),
]
_EXPL = [(re.compile(rx, re.I), t, d) for rx, t, d in _EXPLICIT]
# Xushomadgo'ylikka yo'l qo'ymaymiz: bunday iltimoslar qabul qilinmaydi
SYCOPHANCY = re.compile(
    r"\bdoim\s+maqta|\bhar\s+doim\s+maqta|\bhamma\s+narsaga\s+rozi\s+bo'l|\bhar\s+doim\s+haq\s+deb\s+ayt|"
    r"\bhech\s+qachon\s+tanqid\s+qilma|\bxato\s+qilsam\s+ham\s+(?:maqta|jim)|\bmeni\s+doim\s+qo'llab", re.I)
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
_EN = re.compile(r"\b[a-zA-Z]{3,}\b")


def clamp(v: float) -> float:
    return max(0.0, min(1.0, v))


def parse_explicit(text: str) -> list[tuple[str, float]]:
    return [(t, d) for rx, t, d in _EXPL if rx.search(text or "")]


def weak_signals(text: str) -> list[tuple[str, float]]:
    """Yozish uslubidan juda kuchsiz signal (faqat o'rtacha uzunlikdagi oddiy xabarlar)."""
    t = (text or "").strip()
    if not t or t.startswith("/") or len(t) < 4:
        return []
    out: list[tuple[str, float]] = []
    words = t.split()
    if len(words) <= 7:
        out.append(("brevity", +0.015))
    elif len(words) >= 40:
        out.append(("brevity", -0.015))
    if _EMOJI.search(t):
        out.append(("emoji", +0.03))
    elif len(words) >= 12:
        out.append(("emoji", -0.005))
    en = len(_EN.findall(t))
    if en / max(1, len(words)) > 0.3:
        out.append(("english", +0.02))
    elif len(words) >= 8 and en / len(words) < 0.05:
        out.append(("english", -0.005))
    return out


def style_lines(traits: dict[str, dict]) -> list[str]:
    """traits: {kalit: {value, evidence, locked}} -> ko'rsatmalar ro'yxati (faqat ishonchli va neytraldan uzoqlari)."""
    out = []
    for k, (lo_line, hi_line) in LINES.items():
        t = traits.get(k)
        if not t:
            continue
        if not (t["locked"] or t["evidence"] >= MIN_EVIDENCE):
            continue
        v = t["value"]
        if v >= HI:
            out.append(hi_line)
        elif v <= LO:
            out.append(lo_line)
    return out


def bar(v: float, width: int = 10) -> str:
    n = round(clamp(v) * width)
    return "█" * n + "░" * (width - n)


def describe(traits: dict[str, dict]) -> str:
    """Qisqa jonli ta'rif: 'qisqa, norasmiy, to'g'ri va ochiq'."""
    words = []
    for k, (lo, hi) in TRAITS.items():
        t = traits.get(k)
        if not t or not (t["locked"] or t["evidence"] >= MIN_EVIDENCE):
            continue
        if t["value"] >= HI:
            words.append(hi)
        elif t["value"] <= LO:
            words.append(lo)
    return ", ".join(words) if words else "hali neytral (siz bilan o'rganyapman)"
