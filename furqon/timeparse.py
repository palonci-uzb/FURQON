"""O'zbekcha vaqt iboralarini tahlil qilish: "ertaga 9:00", "30 daqiqadan keyin", "har kuni 07:00".

Hamma hisob mahalliy vaqt (Asia/Tashkent) bo'yicha, bazaga esa UTC yoziladi.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

WEEKDAYS = {"dushanba": 0, "seshanba": 1, "chorshanba": 2, "payshanba": 3, "juma": 4, "shanba": 5, "yakshanba": 6}
WD_NAMES = ["Du", "Se", "Chor", "Pay", "Ju", "Sha", "Yak"]


@dataclass
class Parsed:
    due: datetime          # mahalliy, tz bilan
    repeat: str            # "" | daily | weekdays | weekly:0,2 | monthly
    rest: str              # vaqt iborasidan keyingi matn


def _norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("ʻ", "'").replace("‘", "'").replace("`", "'")
    return re.sub(r"\s+", " ", s).strip()


def _at(day: datetime, hh: int, mm: int) -> datetime:
    return day.replace(hour=hh, minute=mm, second=0, microsecond=0)


def next_due(after: datetime, repeat: str, hh: int, mm: int) -> datetime:
    """`after` dan KEYINGI (qat'iy katta) takrorlanish vaqti."""
    tz = after.tzinfo
    if repeat == "monthly":
        y, m, d = after.year, after.month, after.day
        for _ in range(14):
            last = calendar.monthrange(y, m)[1]
            cand = datetime(y, m, min(d, last), hh, mm, tzinfo=tz)
            if cand > after:
                return cand
            m += 1
            if m == 13:
                m, y = 1, y + 1
    if repeat == "daily":
        days = set(range(7))
    elif repeat == "weekdays":
        days = {0, 1, 2, 3, 4}
    elif repeat.startswith("weekly:"):
        days = {int(x) for x in repeat[7:].split(",") if x != ""}
    else:
        raise ValueError(f"noma'lum takrorlanish: {repeat}")
    for add in range(0, 9):
        cand = _at(after + timedelta(days=add), hh, mm)
        if cand > after and cand.weekday() in days:
            return cand
    raise ValueError("keyingi vaqt topilmadi")


def describe_repeat(repeat: str) -> str:
    if not repeat:
        return "bir marta"
    if repeat == "daily":
        return "har kuni"
    if repeat == "weekdays":
        return "ish kunlari"
    if repeat == "monthly":
        return "har oy"
    if repeat.startswith("weekly:"):
        return "har " + ", ".join(WD_NAMES[int(x)] for x in repeat[7:].split(",") if x != "")
    return repeat


def parse_when(text: str, now: datetime) -> Parsed:
    """now: tz'li mahalliy vaqt. Xato bo'lsa ValueError (o'zbekcha xabar bilan)."""
    s = _norm(text)
    if not s:
        raise ValueError("Vaqt ko'rsatilmagan. Masalan: ertaga 9:00 yoki 30 daqiqadan keyin")

    # 1) nisbiy: "30 daqiqadan keyin", "2 soatdan keyin"
    m = re.match(r"^(\d{1,4})\s*(daqiqa|daq|min|soat|kun)\w*\s+keyin\b\s*(.*)$", s)
    if m:
        n, unit, rest = int(m.group(1)), m.group(2), m.group(3)
        if n <= 0:
            raise ValueError("Vaqt musbat bo'lishi kerak.")
        delta = {"daqiqa": timedelta(minutes=n), "daq": timedelta(minutes=n), "min": timedelta(minutes=n),
                 "soat": timedelta(hours=n), "kun": timedelta(days=n)}[unit]
        due = (now + delta).replace(second=0, microsecond=0)
        if due <= now:
            due += timedelta(minutes=1)
        return Parsed(due, "", _orig_rest(text, rest))

    repeat = ""
    wanted_days: list[int] = []
    consumed = s

    # 2) takrorlanish
    if re.match(r"^har\s+kuni?\b", consumed):
        repeat = "daily"
        consumed = re.sub(r"^har\s+kuni?\b\s*", "", consumed)
    elif re.match(r"^ish\s+kunlari\b", consumed):
        repeat = "weekdays"
        consumed = re.sub(r"^ish\s+kunlari\b\s*", "", consumed)
    elif re.match(r"^har\s+oy\b", consumed):
        repeat = "monthly"
        consumed = re.sub(r"^har\s+oy\b\s*", "", consumed)
    elif re.match(r"^har\s+hafta\b", consumed):
        repeat = "weekly:"
        consumed = re.sub(r"^har\s+hafta\b\s*", "", consumed)
    elif re.match(r"^har\s+(" + "|".join(WEEKDAYS) + r")\b", consumed):
        pat = r"^har\s+((?:(?:%s)(?:\s*(?:,|va)\s*)?)+)" % "|".join(WEEKDAYS)
        mm_ = re.match(pat, consumed)
        if mm_:
            wanted_days = sorted({WEEKDAYS[w] for w in re.findall("|".join(WEEKDAYS), mm_.group(1))})
            repeat = "weekly:" + ",".join(str(d) for d in wanted_days)
            consumed = consumed[mm_.end():].strip()

    # 3) kun: bugun / ertaga / indinga / hafta kuni / sana
    day_offset: int | None = None
    explicit_date: tuple[int, int, int] | None = None
    wd_single: int | None = None
    m = re.match(r"^(bugun|ertaga|indinga)\b\s*", consumed)
    if m:
        day_offset = {"bugun": 0, "ertaga": 1, "indinga": 2}[m.group(1)]
        consumed = consumed[m.end():]
    else:
        m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})\b\s*", consumed)
        if m:
            explicit_date = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            consumed = consumed[m.end():]
        else:
            m = re.match(r"^(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?\s+(?=\d)", consumed)
            if m:
                y = int(m.group(3)) if m.group(3) else now.year
                explicit_date = (y, int(m.group(2)), int(m.group(1)))
                consumed = consumed[m.end():]
            else:
                m = re.match(r"^(" + "|".join(WEEKDAYS) + r")\b\s*", consumed)
                if m and not repeat:
                    wd_single = WEEKDAYS[m.group(1)]
                    consumed = consumed[m.end():]

    # 4) soat
    m = re.match(r"^(\d{1,2})[:.](\d{2})\b\s*(?:da\b\s*)?", consumed)
    if not m:
        m = re.match(r"^(\d{1,2})()\s*da\b\s*", consumed)
    if not m:
        raise ValueError("Soatni tushunmadim. Masalan: 18:00 yoki ertaga 9:00")
    hh, mi = int(m.group(1)), int(m.group(2) or 0)
    if not (0 <= hh <= 23 and 0 <= mi <= 59):
        raise ValueError("Soat noto'g'ri (00:00 dan 23:59 gacha).")
    consumed = consumed[m.end():]
    rest = _orig_rest(text, consumed)

    tz = now.tzinfo
    if repeat:
        if repeat == "weekly:":
            first = _at(now, hh, mi)
            wd = (first if first > now else first + timedelta(days=1)).weekday()
            repeat = f"weekly:{wd}"
        # "har kuni 07:00" shu kundan boshlab, o'tib ketgan bo'lsa keyingisi
        base = _at(now, hh, mi)
        due = base if (base > now and _day_allowed(base, repeat)) else next_due(max(now, base), repeat, hh, mi)
        return Parsed(due, repeat, rest)

    if explicit_date:
        try:
            due = datetime(explicit_date[0], explicit_date[1], explicit_date[2], hh, mi, tzinfo=tz)
        except ValueError:
            raise ValueError("Sana noto'g'ri.") from None
    elif wd_single is not None:
        for add in range(0, 8):
            cand = _at(now + timedelta(days=add), hh, mi)
            if cand.weekday() == wd_single and cand > now:
                due = cand
                break
    elif day_offset is not None:
        due = _at(now + timedelta(days=day_offset), hh, mi)
    else:
        due = _at(now, hh, mi)
        if due <= now:
            due += timedelta(days=1)
    if due <= now:
        raise ValueError("Bu vaqt o'tib ketgan. Kelajakdagi vaqtni yozing.")
    return Parsed(due, "", rest)


def _day_allowed(dt: datetime, repeat: str) -> bool:
    if repeat == "daily":
        return True
    if repeat == "weekdays":
        return dt.weekday() < 5
    if repeat.startswith("weekly:"):
        return dt.weekday() in {int(x) for x in repeat[7:].split(",") if x}
    return True


def _orig_rest(original: str, normalized_rest: str) -> str:
    """Matnning oxirini asl yozilishida (bosh harflar bilan) qaytaradi."""
    n = len(normalized_rest.strip())
    return original.strip()[-n:].strip() if n else ""
