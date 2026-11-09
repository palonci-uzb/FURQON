"""Tahlilchi: haftalik statistika, seriyalar, trendlar, bog'liqliklar. Hammasi deterministik (AI'siz)."""
from __future__ import annotations

import math
from datetime import date, timedelta

from ..memory.store import MemoryStore, parse_iso
from .store import LifeStore, d2s

UZ_DAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
MIN_CORR_N = 5


def pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < MIN_CORR_N or n != len(ys):
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


def _avg(vals) -> float | None:
    vals = list(vals)
    return sum(vals) / len(vals) if vals else None


def _fmt_min(m: float) -> str:
    h, mm = divmod(int(round(m)), 60)
    return ((f"{h} s " if h else "") + (f"{mm} d" if mm or not h else "")).strip()


def goal_current(goal, mem: MemoryStore | None):
    """IELTS maqsadi bo'lsa, joriy qiymat oxirgi natijadan olinadi, aks holda qo'lda kiritilgan."""
    if goal["kind"] == "ielts" and mem is not None:
        title = goal["title"].lower()
        sec = next((s for s in ("listening", "reading", "writing", "speaking") if s in title), None)
        for r in mem.list_results(30):
            if r["band"] is None:
                continue
            rs = (r["section"] or "").lower()
            if (sec and sec in rs) or (not sec and ("overall" in rs or not rs)):
                return r["band"]
    return goal["current"]


def week_report(life: LifeStore, mem: MemoryStore | None, end: date, days: int = 7) -> dict:
    start = end - timedelta(days=days - 1)
    prev_end, prev_start = start - timedelta(days=1), start - timedelta(days=days)
    series = {k: life.series(k, start, end) for k in ("sleep", "mood", "energy", "study", "workout", "water")}
    prev_study = life.series("study", prev_start, prev_end)
    logged_days = {d for s in series.values() for d in s}
    rep: dict = {
        "start": start, "end": end, "days": days, "logged_days": len(logged_days),
        "sleep_avg": _avg(series["sleep"].values()), "mood_avg": _avg(series["mood"].values()),
        "energy_avg": _avg(series["energy"].values()),
        "study_total": sum(series["study"].values()), "study_days": len(series["study"]),
        "study_prev_total": sum(prev_study.values()),
        "workout_total": sum(series["workout"].values()), "workout_days": len(series["workout"]),
        "water_avg": _avg(series["water"].values()),
        "best_study_day": max(series["study"].items(), key=lambda kv: kv[1]) if series["study"] else None,
        "series": series,
    }
    habits = []
    for h in life.list_habits():
        possible = min(days, max(1, (end - max(start, _s2d(h["created_day"]))).days + 1))
        done = len(life.done_days(h["id"], start, end))
        target = min(h["per_week"], possible) if days == 7 else possible
        habits.append({"name": h["name"], "done": done, "target": max(1, target),
                       "pct": round(100 * done / max(1, target)), "streak": life.streak(h["id"], end)})
    rep["habits"] = habits
    if mem is not None:
        s_iso, e_iso = d2s(start), d2s(end)
        c = mem.db
        rep["vocab_added"] = c.query("SELECT COUNT(*) n FROM vocab WHERE substr(added_ts,1,10)>=? AND substr(added_ts,1,10)<=?", (s_iso, e_iso))[0]["n"]
        rep["vocab_reviewed"] = c.query("SELECT COUNT(*) n FROM vocab WHERE substr(last_review,1,10)>=? AND substr(last_review,1,10)<=?", (s_iso, e_iso))[0]["n"]
        rep["vocab_known"] = mem.vocab_counts()["known"]
        rep["results"] = [dict(r) for r in mem.list_results(5)]
        rep["mistakes"] = [dict(m) for m in mem.list_mistakes(3)]
    rep["insights"] = insights(rep)
    return rep


def _s2d(s: str) -> date:
    return date.fromisoformat(s)


def _pairs(a: dict, b: dict):
    days = sorted(set(a) & set(b))
    return [a[d] for d in days], [b[d] for d in days]


def insights(rep: dict) -> list[str]:
    out: list[str] = []
    if rep["logged_days"] < 3:
        return ["Ma'lumot hali kam (3 kundan kam). Har kuni uyqu, o'qish va kayfiyatni yozib boring, shunda aniq xulosa chiqaraman."]
    s = rep["sleep_avg"]
    if s is not None:
        if s < 6.5:
            out.append(f"Uyqu o'rtacha {s:.1f} soat: bu kam. Kam uyqu diqqat va yodlashga ta'sir qiladi, imkon bo'lsa 7 soatga yaqinlashing.")
        elif s >= 7:
            out.append(f"Uyqu o'rtacha {s:.1f} soat: yaxshi, shu ritmni saqlang.")
    prev, cur = rep["study_prev_total"], rep["study_total"]
    if prev > 0:
        ch = (cur - prev) / prev * 100
        if ch >= 20:
            out.append(f"O'qish o'tgan haftadan {ch:.0f}% ko'p ({_fmt_min(cur)}). Barakalla!")
        elif ch <= -20:
            out.append(f"O'qish o'tgan haftadan {abs(ch):.0f}% kam ({_fmt_min(cur)} / {_fmt_min(prev)}). Sababi nima edi?")
    elif cur > 0:
        out.append(f"Bu hafta {_fmt_min(cur)} o'qidingiz.")
    missed = rep["days"] - rep["study_days"]
    if rep["logged_days"] >= 4 and missed >= 3:
        out.append(f"O'qish yozilmagan kunlar: {missed} ta. Kuniga 20 daqiqa bo'lsa ham zanjirni uzmang.")
    hb = sorted(rep["habits"], key=lambda h: h["pct"])
    if hb and hb[0]["pct"] < 50:
        out.append(f"Eng zaif odat: «{hb[0]['name']}» ({hb[0]['done']}/{hb[0]['target']}). Uni kuningizning aniq vaqtiga bog'lab ko'ring.")
    best = max(rep["habits"], key=lambda h: h["streak"], default=None)
    if best and best["streak"] >= 3:
        out.append(f"«{best['name']}» bo'yicha {best['streak']} kunlik seriya 🔥")
    ser = rep["series"]
    for ka, kb, pos, neg in (
            ("sleep", "mood", "uyqu ko'p kunlarda kayfiyat yaxshiroq", "uyqu ko'p kunlarda kayfiyat pastroq"),
            ("sleep", "study", "uyqu ko'p kunlarda ko'proq o'qigansiz", "uyqu ko'p kunlarda kamroq o'qigansiz"),
            ("study", "mood", "ko'p o'qigan kunlarda kayfiyat yaxshiroq", "ko'p o'qigan kunlarda kayfiyat pastroq")):
        xs, ys = _pairs(ser[ka], ser[kb])
        r = pearson(xs, ys)
        if r is not None and abs(r) >= 0.5:
            out.append(f"Bog'liqlik topildi: {pos if r > 0 else neg} (r={r:.2f}, {len(xs)} kun). "
                       f"Bu faqat bog'liqlik, sabab ekani isbotlanmagan.")
    for m in rep.get("mistakes", [])[:1]:
        if m["times"] >= 2:
            out.append(f"Takrorlanayotgan xato: {m['wrong'] or m['note']} → {m['right']} ({m['times']} marta).")
    return out


def format_report(rep: dict, title: str = "Haftalik tahlil") -> str:
    a, b = rep["start"], rep["end"]
    L = [f"📊 {title}: {a.strftime('%d.%m')} – {b.strftime('%d.%m')}  (yozuvli kunlar: {rep['logged_days']}/{rep['days']})"]
    if rep["sleep_avg"] is not None:
        L.append(f"😴 Uyqu: o'rtacha {rep['sleep_avg']:.1f} soat")
    L.append(f"📚 O'qish: {_fmt_min(rep['study_total'])} ({rep['study_days']} kun)"
             + (f", eng yaxshi kun: {rep['best_study_day'][0].strftime('%d.%m')} ({_fmt_min(rep['best_study_day'][1])})" if rep["best_study_day"] else ""))
    if rep["workout_total"]:
        L.append(f"🏃 Sport: {_fmt_min(rep['workout_total'])} ({rep['workout_days']} kun)")
    if rep["mood_avg"] is not None:
        L.append(f"🙂 Kayfiyat: {rep['mood_avg']:.1f}/5" + (f", energiya {rep['energy_avg']:.1f}/5" if rep["energy_avg"] is not None else ""))
    if rep["water_avg"] is not None:
        L.append(f"💧 Suv: kuniga o'rtacha {rep['water_avg'] / 1000:.1f} l")
    if rep["habits"]:
        L.append("✅ Odatlar: " + "; ".join(
            f"{h['name']} {h['done']}/{h['target']}" + (f" 🔥{h['streak']}" if h["streak"] >= 3 else "") for h in rep["habits"]))
    if "vocab_added" in rep:
        L.append(f"📖 Lug'at: +{rep['vocab_added']} yangi, {rep['vocab_reviewed']} ta takrorlandi, jami yodlangan {rep['vocab_known']}")
    if rep.get("results"):
        r = rep["results"][0]
        sc = f"{r['score']:g}/{r['max_score']:g}" if r["score"] is not None and r["max_score"] else ""
        bd = f"Band {r['band']:g}" if r["band"] is not None else ""
        L.append("🎯 Oxirgi natija: " + " ".join(x for x in (r["exam"], r["section"], sc, bd) if x))
    if rep["insights"]:
        L.append("\n💡 Xulosalar:\n" + "\n".join(f"• {i}" for i in rep["insights"]))
    return "\n".join(L)
