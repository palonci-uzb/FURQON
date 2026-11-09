"""LifeCenter: kundalik yozuvlar, odatlar, maqsadlar, reja va tahlil; rejalashtirilgan xabarlar."""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

from ..ai.persona import system_prompt
from ..memory.center import MemoryCenter
from .analyst import format_report, goal_current, week_report
from .parse import is_pure_log, mentions_done, norm_text, parse_log
from .store import LifeStore
from .strategist import STUDY_TARGET_DEFAULT, daily_plan, goal_line, strategy_prompt

log = logging.getLogger("furqon.life")
UTC = timezone.utc
LATE_WINDOW = timedelta(hours=3)         # server uxlab qolgan bo'lsa, 3 soatdan eski xabar yuborilmaydi
WEEKDAYS = {"du": 0, "mo": 0, "se": 1, "tu": 1, "ch": 2, "we": 2, "pa": 3, "th": 3, "ju": 4, "fr": 4,
            "sh": 5, "sa": 5, "ya": 6, "su": 6}
DEFAULTS = {"brief_morning": "07:00", "brief_evening": "21:30", "brief_weekly": "sun 20:00"}


@dataclass
class AutoLog:
    lines: list[str] = field(default_factory=list)
    pure: bool = False
    support: str = ""

    @property
    def text(self) -> str:
        return ("📝 Yozildi: " + "; ".join(self.lines) + (f"\n{self.support}" if self.support else "")) if self.lines else ""


def parse_hhmm(s: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", s or "")
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return int(m.group(1)), int(m.group(2))


def parse_weekly(s: str) -> tuple[int, int, int] | None:
    """'sun 20:00' / 'yakshanba 20:00' -> (weekday, h, m)"""
    parts = (s or "").split()
    if len(parts) != 2 or parts[0][:2].lower() not in WEEKDAYS:
        return None
    t = parse_hhmm(parts[1])
    return (WEEKDAYS[parts[0][:2].lower()], *t) if t else None


class LifeCenter:
    def __init__(self, db, memory: MemoryCenter | None, tz: ZoneInfo, send: Callable[[str], None] | None = None,
                 notify=None):
        self.db = db
        self.store = LifeStore(db)
        self.memory = memory
        self.tz = tz
        self.send = send
        self.notify = notify
        self._lock = threading.Lock()

    @property
    def mem(self):
        return self.memory.store if self.memory else None

    def set_sender(self, fn: Callable[[str], None]) -> None:
        self.send = fn

    def now(self) -> datetime:
        return datetime.now(self.tz)

    # ---------- sozlamalar ----------
    def study_target(self) -> int:
        try:
            return max(5, min(600, int(self.db.get_setting("study_target", str(STUDY_TARGET_DEFAULT)))))
        except ValueError:
            return STUDY_TARGET_DEFAULT

    def briefing_on(self) -> bool:
        return self.db.get_setting("brief_on", "0") == "1"

    def brief_setting(self, key: str) -> str:
        return self.db.get_setting(key, DEFAULTS[key]) or DEFAULTS[key]

    # ---------- avtomatik yozish ----------
    def autolog(self, text: str, inbox_id: int | None = None, now: datetime | None = None) -> AutoLog:
        now = (now or self.now()).astimezone(self.tz)
        today = now.date()
        parsed, day = parse_log(text, today)
        res = AutoLog()
        suffix = "" if day == today else f" ({day.strftime('%d.%m')})"
        for p in parsed:
            self.store.add_entry(p.kind, p.value, day, source="auto", source_id=inbox_id, now=now)
            res.lines.append(p.pretty() + suffix)
            if p.kind == "mood" and p.value <= 2:
                res.support = "Qiyin kun ekan. Xohlasangiz nima bo'lganini yozing, gaplashamiz."
        if mentions_done(text):
            t = norm_text(text)
            for h in self.store.list_habits():
                if re.search(r"(?<!\w)" + re.escape(h["norm"]) + r"(?!\w)", t) and self.store.mark_done(h["id"], day, now):
                    res.lines.append(f"odat «{h['name']}» ✅ (seriya {self.store.streak(h['id'], today)} kun)")
        res.pure = bool(res.lines) and is_pure_log(text, res.lines)
        return res

    # ---------- AI uchun kontekst ----------
    def context(self) -> str:
        today = self.now().date()
        start = today - timedelta(days=6)
        parts = []
        sl = list(self.store.series("sleep", start, today).values())
        st = sum(self.store.series("study", start, today).values())
        md = list(self.store.series("mood", start, today).values())
        bits = []
        if sl:
            bits.append(f"uyqu o'rtacha {sum(sl) / len(sl):.1f} soat")
        if st:
            bits.append(f"o'qish jami {int(st)} daqiqa")
        if md:
            bits.append(f"kayfiyat o'rtacha {sum(md) / len(md):.1f}/5")
        if bits:
            parts.append("Hayot (oxirgi 7 kun): " + ", ".join(bits))
        goals = self.store.list_goals()[:3]
        if goals:
            parts.append("Maqsadlari: " + "; ".join(goal_line(g, self.mem, today) for g in goals))
        streaks = [f"{h['name']} {self.store.streak(h['id'], today)} kun" for h in self.store.list_habits()
                   if self.store.streak(h["id"], today) >= 2]
        if streaks:
            parts.append("Odat seriyalari: " + ", ".join(streaks))
        return "\n".join(parts)[:700]

    # ---------- matnlar ----------
    def today_text(self, now: datetime | None = None) -> str:
        now = now or self.now()
        today = now.date()
        v = self.store.day_values(today)
        L = [f"📆 Bugun, {today.strftime('%d.%m')}"]
        if not v:
            L.append("Hali yozuv yo'q. Masalan: «7 soat uxladim», «ingliz 90 daqiqa o'qidim», «kayfiyat 4».")
        else:
            if "sleep" in v:
                L.append(f"😴 Uyqu: {v['sleep']:g} soat")
            if "study" in v:
                L.append(f"📚 O'qish: {int(v['study'])} daqiqa (maqsad {self.study_target()})")
            if "workout" in v:
                L.append(f"🏃 Sport: {int(v['workout'])} daqiqa")
            if "water" in v:
                L.append(f"💧 Suv: {v['water'] / 1000:.1f} l")
            if "mood" in v:
                L.append(f"🙂 Kayfiyat: {v['mood']:g}/5")
            if "energy" in v:
                L.append(f"⚡ Energiya: {v['energy']:g}/5")
        hs = self.store.list_habits()
        if hs:
            L.append("Odatlar: " + ", ".join(("✅ " if self.store.is_done(h["id"], today) else "⬜ ") + h["name"] for h in hs))
        return "\n".join(L)

    def plan_text(self, now: datetime | None = None, with_ai: bool = False) -> str:
        now = now or self.now()
        plan = daily_plan(self.store, self.mem, now, self.study_target())
        text = plan["text"]
        if with_ai:
            c = self._ai_comment("kunlik", plan["text"], now)
            if c:
                text += "\n\n🧭 " + c
        return text

    def report_text(self, days: int = 7, now: datetime | None = None) -> str:
        now = now or self.now()
        rep = week_report(self.store, self.mem, now.date(), days)
        return format_report(rep, "Haftalik tahlil" if days == 7 else f"{days} kunlik tahlil")

    def goals_text(self) -> str:
        today = self.now().date()
        gs = self.store.list_goals()
        return "\n".join(f"#{g['id']} {goal_line(g, self.mem, today)}" for g in gs)

    def strategy_text(self, now: datetime | None = None) -> str:
        now = now or self.now()
        rep = week_report(self.store, self.mem, now.date(), 7)
        report = format_report(rep)
        c = self._ai_comment("haftalik", report, now, extra_goals=self.goals_text())
        if c:
            return report + "\n\n🧭 Strategiya:\n" + c
        return report + ("\n\n(AI hozir javob bermadi yoki ulanmagan: yuqorida faqat statistika asosidagi xulosalar.)")

    def checkin_text(self, now: datetime | None = None) -> str:
        now = now or self.now()
        L = ["🌙 Kun qanday o'tdi?", self.today_text(now), ""]
        open_h = [h["name"] for h in self.store.list_habits() if not self.store.is_done(h["id"], now.date())]
        if open_h:
            L.append("Bajarilmagan odatlar: " + ", ".join(open_h) + "  (bajargan bo'lsangiz: «ingliz qildim» yoki /habit done ...)")
        L.append("Yozing: «7 soat uxladim», «ingliz 90 daqiqa o'qidim», «kayfiyat 4, energiya 3».")
        return "\n".join(L)

    def _ai_comment(self, horizon: str, body: str, now: datetime, extra_goals: str = "") -> str | None:
        if not self.memory or not self.memory.ai_ready():
            return None
        ctx = "\n".join(x for x in (self.memory.context(), self.context()) if x)
        user = strategy_prompt(body, self.plan_text(now) if horizon == "haftalik" else "", extra_goals or self.goals_text(), horizon)
        return self.memory._ai(system_prompt(self.tz, ctx), user, "smart", 450, 0.5)

    # ---------- rejalashtirilgan xabarlar ----------
    def _due(self, kind: str, now: datetime) -> bool:
        key = f"brief_last_{kind}"
        today = now.date().isoformat()
        if self.db.get_setting(key, "") == today:
            return False
        if kind == "weekly":
            w = parse_weekly(self.brief_setting("brief_weekly"))
            if not w or now.weekday() != w[0]:
                return False
            hh, mm = w[1], w[2]
        else:
            t = parse_hhmm(self.brief_setting(f"brief_{kind}"))
            if not t:
                return False
            hh, mm = t
        target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        return timedelta(0) <= now - target <= LATE_WINDOW

    def tick(self, now: datetime | None = None) -> list[str]:
        """Vaqti kelgan xabarlarni yuboradi. Har xabar kuniga bir marta (idempotent)."""
        if not self.briefing_on():
            return []
        if not self._lock.acquire(blocking=False):
            return []
        sent: list[str] = []
        try:
            now = (now or self.now()).astimezone(self.tz)
            for kind in ("morning", "evening", "weekly"):
                if not self._due(kind, now):
                    continue
                self.db.set_setting(f"brief_last_{kind}", now.date().isoformat())   # avval belgilaymiz: xatoda takrorlanmasin
                try:
                    if kind == "morning":
                        title, text = "Bugungi reja", self.plan_text(now, with_ai=True)
                    elif kind == "evening":
                        title, text = "Kunni yakunlash", self.checkin_text(now)
                    else:
                        title, text = "Haftalik tahlil", self.strategy_text(now)
                    self._deliver(kind, title, text, now)
                    sent.append(kind)
                except Exception:  # noqa: BLE001
                    log.exception("%s xabarini tayyorlashda xato", kind)
        finally:
            self._lock.release()
        return sent

    def _deliver(self, kind: str, title: str, text: str, now: datetime) -> None:
        if self.send:
            self.send(text)
        if self.notify is not None and self.notify.store.list_devices():
            short = text.split("\n", 1)[1] if "\n" in text else text
            self.notify.store.add_notification(title, now.astimezone(UTC), short[:240], kind="info", priority="normal",
                                               source="life", dedupe_key=f"life:{kind}:{now.date().isoformat()}")

    def run_forever(self, stop: threading.Event, interval: float = 60.0) -> None:
        while not stop.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001
                log.exception("life aylanishida xato")
            stop.wait(interval)
