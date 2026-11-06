"""Inbox matnidan tuzilgan ma'lumot ajratish (AI orqali) va uni xavfsiz tekshirish."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .textparse import clip, has_secret
from .store import FACT_KINDS, MISTAKE_CATS

EXTRACT_SYSTEM = (
    "Sen ma'lumot ajratuvchi modulsan. Foydalanuvchi (ingliz tilini, IELTS'ni o'rganayotgan o'zbek) xabarlaridan "
    "FAQAT matnda aniq yozilgan ma'lumotni ajrat. Taxmin qilma, to'qima. Parol, token, karta raqami, kalit kabi "
    "maxfiy narsalarni HECH QACHON ajratma.\\n"
    "Faqat bitta JSON obyekt qaytar (izoh, markdown yo'q), shu shaklda:\\n"
    '{"vocab":[{"word":"","pos":"","meaning_uz":"","example":"","plain":[""],"topic":"","src":0}],'
    '"results":[{"exam":"","section":"","score":0,"max":0,"band":0,"date":"","note":"","src":0}],'
    '"mistakes":[{"category":"grammar|vocab|spelling|listening|reading|writing|speaking|other","wrong":"","right":"",'
    '"note":"","src":0}],'
    '"facts":[{"kind":"profile|goal|habit|preference|schedule|health|study|note","text":"","importance":3,"src":0}]}\\n'
    "Qoidalar:\\n"
    "- vocab: foydalanuvchi o'rganmoqchi/yodlayotgan inglizcha so'z yoki ibora. 'plain' = shu so'z o'rniga "
    "o'rganuvchi odatda ishlatadigan 1-3 ta ODDIY ingliz so'zi/iborasi (masalan crucial uchun important). "
    "Bilmasang plain bo'sh qoldir.\\n"
    "- results: test natijalari (IELTS Listening 38/40, Band 8.5 kabi). Bilinmagan maydon null.\\n"
    "- mistakes: foydalanuvchi qilgan xato va to'g'ri varianti.\\n"
    "- facts: foydalanuvchi haqida barqaror ma'lumot (maqsad, odat, jadval, afzallik, o'qish rejasi). "
    "Bir martalik gap yoki savol fakt emas. Har fakt qisqa, uchinchi shaxsda emas, 'Ega ...' shaklida.\\n"
    "- 'src' = xabar raqami ([#N] belgisidan). Hech narsa topilmasa bo'sh ro'yxatlar qaytar."
).replace("\\n", "\n")

ENRICH_SYSTEM = (
    "Sen ingliz tili lug'at yordamchisisan. Berilgan so'zlar uchun faqat JSON qaytar: "
    '{"items":[{"word":"","pos":"n|v|adj|adv|prep|phr","meaning_uz":"","example":"","plain":[""]}]}. '
    "'example' = bitta qisqa, tabiiy ingliz gapi (B2 daraja). 'plain' = shu so'z o'rniga o'rganuvchi "
    "odatda ishlatadigan 1-3 ODDIY ingliz so'zi yoki iborasi (masalan crucial -> important). "
    "Ishonching komil bo'lmasa maydonni bo'sh qoldir. Izoh yozma."
)


@dataclass
class Extracted:
    vocab: list[dict] = field(default_factory=list)
    results: list[dict] = field(default_factory=list)
    mistakes: list[dict] = field(default_factory=list)
    facts: list[dict] = field(default_factory=list)

    def empty(self) -> bool:
        return not (self.vocab or self.results or self.mistakes or self.facts)


def parse_json_obj(text: str) -> dict | None:
    """AI javobidan JSON obyektni oladi (```json ... ``` yoki atrofida matn bo'lsa ham)."""
    if not text:
        return None
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    for cand in (t, t[t.find("{"):t.rfind("}") + 1] if "{" in t and "}" in t else ""):
        if not cand:
            continue
        try:
            v = json.loads(cand)
            if isinstance(v, dict):
                return v
        except ValueError:
            continue
    return None


def _list(v) -> list:
    return v if isinstance(v, list) else []


def _num(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


def sanitize(obj: dict, valid_srcs: set[int] | None = None) -> Extracted:
    """AI chiqishini tekshiradi: turlar, uzunliklar, maxfiy matnlar, soni cheklovi."""
    out = Extracted()

    def src(d: dict):
        s = d.get("src")
        s = int(s) if isinstance(s, (int, float)) and not isinstance(s, bool) else None
        return s if (valid_srcs is None or s in valid_srcs) else None

    for d in _list(obj.get("vocab"))[:60]:
        if not isinstance(d, dict):
            continue
        w = clip(d.get("word"), 60)
        if not w or not re.search(r"[A-Za-z]", w) or has_secret(w):
            continue
        plain = [clip(p, 40) for p in _list(d.get("plain")) if isinstance(p, str) and clip(p, 40)][:3]
        out.vocab.append({"word": w, "pos": clip(d.get("pos"), 8), "meaning": clip(d.get("meaning_uz"), 160),
                          "example": clip(d.get("example"), 200), "plain": plain, "topic": clip(d.get("topic"), 40),
                          "src": src(d)})
    for d in _list(obj.get("results"))[:20]:
        if not isinstance(d, dict):
            continue
        score, mx, band = _num(d.get("score")), _num(d.get("max")), _num(d.get("band"))
        if score is None and band is None:
            continue
        out.results.append({"exam": clip(d.get("exam"), 30), "section": clip(d.get("section"), 30), "score": score,
                            "max_score": mx, "band": band, "taken_on": clip(d.get("date"), 20),
                            "note": clip(d.get("note"), 200), "src": src(d)})
    for d in _list(obj.get("mistakes"))[:40]:
        if not isinstance(d, dict):
            continue
        cat = clip(d.get("category"), 20).lower()
        wrong, right, note = clip(d.get("wrong"), 160), clip(d.get("right"), 160), clip(d.get("note"), 200)
        if not (wrong or note) or any(has_secret(x) for x in (wrong, right, note)):
            continue
        out.mistakes.append({"category": cat if cat in MISTAKE_CATS else "other", "wrong": wrong, "right": right,
                             "note": note, "src": src(d)})
    for d in _list(obj.get("facts"))[:30]:
        if not isinstance(d, dict):
            continue
        t = clip(d.get("text"), 300)
        if len(t) < 6 or has_secret(t):
            continue
        k = clip(d.get("kind"), 20).lower()
        imp = d.get("importance")
        imp = int(imp) if isinstance(imp, (int, float)) and not isinstance(imp, bool) else 3
        out.facts.append({"kind": k if k in FACT_KINDS else "note", "text": t, "importance": max(1, min(5, imp)),
                          "src": src(d)})
    return out


def build_batch(items: list[tuple[int, str]], max_chars: int = 6000) -> tuple[str, list[int]]:
    """[(inbox_id, matn)] -> '[#id] matn' bloklari. Sig'maganlari keyingi batchga qoladi."""
    parts, used, total = [], [], 0
    for iid, text in items:
        block = f"[#{iid}] {text.strip()[:2500]}"
        if parts and total + len(block) > max_chars:
            break
        parts.append(block)
        used.append(iid)
        total += len(block)
    return "\n\n".join(parts), used


def parse_enrich(text: str) -> list[dict]:
    obj = parse_json_obj(text) or {}
    out = []
    for d in _list(obj.get("items"))[:30]:
        if isinstance(d, dict) and clip(d.get("word"), 60):
            out.append({"word": clip(d.get("word"), 60), "pos": clip(d.get("pos"), 8),
                        "meaning": clip(d.get("meaning_uz"), 160), "example": clip(d.get("example"), 200),
                        "plain": [clip(p, 40) for p in _list(d.get("plain")) if isinstance(p, str)][:3]})
    return out
