"""Kun rejasi mantig'i (sof Python, AI'siz): arifmetikani tekshirish, noaniqlikni topish, vaqt jadvalini qurish, siljitish.
Asosiy g'oya: AI rasm/matndan faqat ma'lumotni ajratadi. Hisob-kitobni va «bu aniq emas» degan xulosani shu modul qiladi."""
from __future__ import annotations

import re

DAY = 1440
TIME_RE = re.compile(r"^([01]?\d|2[0-3])[:.]([0-5]\d)$")
MAX_ITEMS = 30


def to_min(s: str) -> int | None:
    m = TIME_RE.match((s or "").strip())
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def hhmm(m: int) -> str:
    m %= DAY
    return f"{m // 60:02d}:{m % 60:02d}"


def dur(m: int) -> str:
    h, mm = divmod(int(m), 60)
    return (f"{h} soat" if h else "") + (" " if h and mm else "") + (f"{mm} daqiqa" if mm or not h else "")


def normalize(raw) -> list[dict]:
    """AI chiqargan ro'yxatni tozalaydi. Noto'g'ri elementlar tashlanadi."""
    out: list[dict] = []
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        name = " ".join(str(r.get("name") or "").split())[:40]
        try:
            minutes, count = int(r.get("minutes")), int(r.get("count") or 1)
        except (TypeError, ValueError):
            continue
        if not name or not (1 <= minutes <= DAY) or not (1 <= count <= 12):
            continue
        it = {"name": name, "minutes": minutes, "count": count, "times": None, "at": None, "stated_after": None}
        times = [to_min(str(t)) for t in (r.get("times") or [])]
        if times and all(t is not None for t in times) and len(times) == count:
            it["times"] = [hhmm(t) for t in times]            # type: ignore[arg-type]
        at = to_min(str(r.get("at") or ""))
        if at is not None and count == 1:
            it["at"] = hhmm(at)
        sa = r.get("stated_after")
        if isinstance(sa, (int, float)) and not isinstance(sa, bool) and 0 <= sa <= DAY:
            it["stated_after"] = int(sa)
        out.append(it)
        if len(out) >= MAX_ITEMS:
            break
    return out


def check_arithmetic(items: list[dict], start: int = DAY) -> tuple[list[str], int]:
    """Daftardagi qoldiqlarni (stated_after) haqiqiy hisob bilan solishtiradi. Har qator o'zicha tekshiriladi,
    shuning uchun bitta xato keyingilarini «xato» qilib ko'rsatmaydi. Qaytaradi: (muammolar, haqiqiy bo'sh vaqt)."""
    issues: list[str] = []
    real = stated_prev = start
    group: list[dict] = []
    for it in items:
        total = it["minutes"] * it["count"]
        real -= total
        group.append(it)
        sa = it["stated_after"]
        if sa is None:
            continue
        computed = sum(g["minutes"] * g["count"] for g in group)
        written = stated_prev - sa
        if abs(computed - written) > 3:
            parts = " + ".join(f"{g['count']}×{g['minutes']} daq" if g["count"] > 1 else f"{g['minutes']} daq" for g in group)
            names = ", ".join(g["name"] for g in group)
            issues.append(f"{names}: {parts} = {dur(computed)}, lekin daftarda {dur(written)} ayirilgan")
        stated_prev, group = sa, []
    return issues, max(real, 0) if real >= 0 else real


def needs_times(items: list[dict]) -> list[dict]:
    """Takrorlanadigan (namoz x5, choy x3) lekin aniq vaqti yo'q elementlar: vaqtlarini so'rash kerak."""
    return [i for i in items if i["count"] > 1 and not i["times"]]


def build_timeline(items: list[dict], wake: str, sleep: str) -> dict:
    """wake..sleep oralig'ida jadval quradi. Qat'iy vaqtlilar joyida turadi, qolganlari ketma-ket bo'sh joyga joylanadi.
    Qaytaradi: {'blocks': [...], 'overflow': [...], 'conflicts': [...], 'free': [(start,end)], 'free_min': int}"""
    w, s = to_min(wake), to_min(sleep)
    if w is None or s is None:
        raise ValueError("uyg'onish va uyqu vaqti kerak")
    length = (s - w) % DAY or DAY
    blocks: list[dict] = []
    flexible: list[tuple[str, int]] = []
    conflicts: list[str] = []
    for it in items:
        if it["name"].lower() in ("uyqu", "sleep"):
            continue                                   # uyqu oynadan tashqarida (uyg'onish..uyqu)
        times = it["times"] or ([it["at"]] if it["at"] else None)
        if times:
            for t in times:
                blocks.append({"name": it["name"], "start": (to_min(t) - w) % DAY, "dur": it["minutes"], "fixed": 1})
        else:
            flexible.append((it["name"], it["minutes"]))
    blocks.sort(key=lambda b: b["start"])
    for a, b in zip(blocks, blocks[1:]):
        if a["start"] + a["dur"] > b["start"]:
            conflicts.append(f"{a['name']} ({hhmm(w + a['start'])}) va {b['name']} ({hhmm(w + b['start'])}) ustma-ust tushadi")
    for b in blocks:
        if b["start"] + b["dur"] > length:
            conflicts.append(f"{b['name']} ({hhmm(w + b['start'])}) uyqu vaqtidan o'tib ketadi")

    def gaps() -> list[tuple[int, int]]:
        g, cur = [], 0
        for b in sorted(blocks, key=lambda x: x["start"]):
            if b["start"] > cur:
                g.append((cur, b["start"]))
            cur = max(cur, b["start"] + b["dur"])
        if cur < length:
            g.append((cur, length))
        return g

    overflow: list[str] = []
    cursor = 0
    for name, d in flexible:
        placed = False
        for gs, ge in gaps():
            st = max(gs, cursor)
            if ge - st >= d:
                blocks.append({"name": name, "start": st, "dur": d, "fixed": 0})
                cursor = st + d
                placed = True
                break
        if not placed:
            overflow.append(f"{name} ({dur(d)}) sig'madi")
    blocks.sort(key=lambda x: x["start"])
    free = [(a, b) for a, b in gaps() if b - a >= 15]
    # start mutlaq daqiqa: 1440 dan oshsa, yarim tundan keyingi (ertasi kun) vaqt
    return {"blocks": [{**b, "start": w + b["start"]} for b in blocks], "overflow": overflow,
            "conflicts": conflicts, "free": [(w + a, w + b) for a, b in free],
            "free_min": sum(b - a for a, b in free), "wake": w, "length": length}


def shift_after(blocks: list[dict], idx: int, new_end: int) -> list[dict]:
    """blocks[idx] aslida new_end da tugadi (daqiqa, kun boshidan). Keyingi QAT'IY BO'LMAGAN bloklar kerak bo'lsa suriladi,
    qat'iylari joyida qoladi. Surilgan blok qat'iy blokka tegsa, 'clash' belgilanadi (qaror egasiga)."""
    out = [dict(b) for b in blocks]
    cur = new_end
    for b in out[idx + 1:]:
        if b["status"] in ("done", "skipped"):
            continue
        if b["fixed"]:
            b["clash"] = 1 if cur > b["start_min"] else 0
            cur = max(cur, b["start_min"] + b["dur_min"])
            continue
        if b["start_min"] < cur:
            b["start_min"] = cur
            b["moved"] = 1
        cur = b["start_min"] + b["dur_min"]
    return out
