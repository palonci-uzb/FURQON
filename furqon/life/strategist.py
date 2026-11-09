"""Strateg: kunlik reja (deterministik) va AI izohi uchun so'rov."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from ..memory.store import MemoryStore
from .analyst import UZ_DAYS, goal_current
from .store import LifeStore, s2d

STUDY_TARGET_DEFAULT = 60


def goal_line(g, mem: MemoryStore | None, today: date) -> str:
    cur = goal_current(g, mem)
    s = f"{g['title']}"
    if g["target"] is not None:
        s += f": {cur:g}" if cur is not None else ": hali boshlanmagan"
        s += f" / {g['target']:g}" + (f" {g['unit']}" if g["unit"] else "")
    if g["deadline"]:
        try:
            left = (s2d(g["deadline"]) - today).days
            s += f" ({left} kun qoldi)" if left >= 0 else f" (muddat {-left} kun oldin o'tgan!)"
        except ValueError:
            pass
    return s


def daily_plan(life: LifeStore, mem: MemoryStore | None, now: datetime, study_target: int = STUDY_TARGET_DEFAULT) -> dict:
    today = now.date()
    items: list[str] = []
    notes: list[str] = []

    y = life.day_values(today - timedelta(days=1))
    if y.get("sleep") is not None and y["sleep"] < 6:
        notes.append(f"Kecha {y['sleep']:g} soat uxlagansiz: eng og'ir vazifani ertalabga qo'ying, kechga yengilini.")
    if y.get("energy") is not None and y["energy"] <= 2:
        notes.append("Kecha energiya past edi: bugun reja kichikroq, lekin uzilmasin.")

    goals = life.list_goals()
    soon = []
    for g in goals:
        if g["deadline"]:
            try:
                soon.append(((s2d(g["deadline"]) - today).days, g))
            except ValueError:
                pass
    for days_left, g in sorted(soon, key=lambda x: x[0])[:2]:
        if days_left <= 45:
            items.append("🎯 " + goal_line(g, mem, today))
    if not soon and goals:
        items.append("🎯 " + goal_line(goals[0], mem, today))

    done_today = life.day_values(today).get("study", 0)
    left = max(0, study_target - done_today)
    if left > 0:
        items.append(f"📚 O'qish: bugun kamida {left:g} daqiqa (maqsad {study_target})")

    if mem is not None:
        due = len(mem.due_vocab(limit=50))
        if due:
            items.append(f"📖 {due} ta so'zni takrorlash: /review (taxminan {max(3, min(15, due))} daqiqa)")
        weak = mem.list_mistakes(1)
        if weak and weak[0]["times"] >= 2:
            m = weak[0]
            items.append(f"✍️ Takroriy xato ustida ishlang: {m['wrong'] or m['note']}" + (f" → {m['right']}" if m["right"] else ""))

    habits = []
    for h in life.list_habits():
        if life.is_done(h["id"], today):
            continue
        st = life.streak(h["id"], today)
        habits.append((st, h))
    for st, h in sorted(habits, key=lambda x: -x[0]):
        items.append(f"✅ {h['name']}" + (f" (🔥 {st} kunlik seriya uzilmasin)" if st >= 2 else ""))

    head = f"📅 Bugungi reja: {UZ_DAYS[today.weekday()]}, {today.strftime('%d.%m')}"
    if not items:
        items.append("Bugun uchun vazifa yo'q. Maqsad qo'shing: /goal add, odat qo'shing: /habit add")
    text = head + "\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(items, 1))
    if notes:
        text += "\n\n" + "\n".join(f"⚠ {n}" for n in notes)
    return {"items": items, "notes": notes, "text": text}


STRATEGY_SYSTEM_HINT = (
    "Quyida eganing haqiqiy statistikasi va rejasi berilgan. Faqat shu ma'lumotga tayanib, o'zbekcha, "
    "ko'pi bilan 7 gapda: 1) eng muhim kuzatuv, 2) bitta asosiy xavf, 3) keyingi kun/hafta uchun 2 aniq qadam, "
    "4) samimiy motivatsiya. Raqam to'qima, ma'lumot yo'q joyni 'ma'lumot kam' de."
)


def strategy_prompt(report_text: str, plan_text: str, goals_text: str, horizon: str) -> str:
    return (f"{STRATEGY_SYSTEM_HINT}\nUfq: {horizon}\n\n{report_text}\n\nMaqsadlar:\n{goals_text or '(yo`q)'}\n\n{plan_text}")
