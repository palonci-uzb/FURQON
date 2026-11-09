"""Hayot ombori: kundalik yozuvlar, odatlar, maqsadlar."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from ..db import Database
from ..memory.textparse import clip, norm

UTC = timezone.utc
SUM_KINDS = ("study", "workout", "water")          # kun ichida qo'shiladi
LAST_KINDS = ("sleep", "mood", "energy")           # kunning oxirgi qiymati olinadi
KINDS = SUM_KINDS + LAST_KINDS


def d2s(d: date) -> str:
    return d.isoformat()


def s2d(s: str) -> date:
    return date.fromisoformat(s)


def utc_iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class LifeStore:
    def __init__(self, db: Database):
        self.db = db

    # ================= yozuvlar =================
    def add_entry(self, kind: str, value: float, day: date, note: str = "", source: str = "manual",
                  source_id: int | None = None, now: datetime | None = None) -> int:
        if kind not in KINDS:
            raise ValueError(f"noma'lum tur: {kind}")
        cur = self.db.execute("INSERT INTO entries(ts,day,kind,value,note,source,source_id) VALUES(?,?,?,?,?,?,?)",
                              (utc_iso(now or datetime.now(UTC)), d2s(day), kind, float(value), clip(note, 200),
                               source, source_id))
        return int(cur.lastrowid)

    def last_entry(self):
        r = self.db.query("SELECT * FROM entries ORDER BY id DESC LIMIT 1")
        return r[0] if r else None

    def delete_entry(self, eid: int) -> bool:
        return self.db.execute("DELETE FROM entries WHERE id=?", (eid,)).rowcount > 0

    def day_values(self, day: date) -> dict[str, float]:
        out: dict[str, float] = {}
        for k in SUM_KINDS:
            r = self.db.query("SELECT SUM(value) v FROM entries WHERE day=? AND kind=?", (d2s(day), k))[0]["v"]
            if r is not None:
                out[k] = float(r)
        for k in LAST_KINDS:
            r = self.db.query("SELECT value FROM entries WHERE day=? AND kind=? ORDER BY id DESC LIMIT 1",
                              (d2s(day), k))
            if r:
                out[k] = float(r[0]["value"])
        return out

    def series(self, kind: str, start: date, end: date) -> dict[date, float]:
        """{kun: qiymat} (start..end, ikkalasi ham kiradi). Yozuvi bo'lmagan kunlar yo'q."""
        out: dict[date, float] = {}
        d = start
        while d <= end:
            v = self.day_values(d).get(kind)
            if v is not None:
                out[d] = v
            d += timedelta(days=1)
        return out

    # ================= odatlar =================
    def add_habit(self, name: str, per_week: int, today: date) -> tuple[int, bool]:
        name = clip(name, 50)
        key = norm(name)
        if not key:
            raise ValueError("bo'sh nom")
        per_week = max(1, min(7, per_week))
        r = self.db.query("SELECT id, active FROM habits WHERE norm=?", (key,))
        if r:
            self.db.execute("UPDATE habits SET active=1, per_week=?, name=? WHERE id=?", (per_week, name, r[0]["id"]))
            return int(r[0]["id"]), not r[0]["active"]
        cur = self.db.execute("INSERT INTO habits(name,norm,per_week,created_day) VALUES(?,?,?,?)",
                              (name, key, per_week, d2s(today)))
        return int(cur.lastrowid), True

    def list_habits(self, active_only: bool = True):
        return self.db.query("SELECT * FROM habits" + (" WHERE active=1" if active_only else "") + " ORDER BY id")

    def find_habit(self, ref: str):
        ref = ref.strip()
        if ref.isdigit():
            r = self.db.query("SELECT * FROM habits WHERE id=?", (int(ref),))
            if r:
                return r[0]
        key = norm(ref)
        r = self.db.query("SELECT * FROM habits WHERE norm=?", (key,))
        if r:
            return r[0]
        cand = [h for h in self.list_habits() if key and key in h["norm"]]
        return cand[0] if len(cand) == 1 else None

    def remove_habit(self, ref: str) -> bool:
        h = self.find_habit(ref)
        if not h:
            return False
        self.db.execute("UPDATE habits SET active=0 WHERE id=?", (h["id"],))
        return True

    def mark_done(self, habit_id: int, day: date, now: datetime | None = None) -> bool:
        cur = self.db.execute("INSERT OR IGNORE INTO habit_logs(habit_id,day,ts) VALUES(?,?,?)",
                              (habit_id, d2s(day), utc_iso(now or datetime.now(UTC))))
        return cur.rowcount > 0

    def undo_done(self, habit_id: int, day: date) -> bool:
        return self.db.execute("DELETE FROM habit_logs WHERE habit_id=? AND day=?", (habit_id, d2s(day))).rowcount > 0

    def is_done(self, habit_id: int, day: date) -> bool:
        return bool(self.db.query("SELECT 1 FROM habit_logs WHERE habit_id=? AND day=?", (habit_id, d2s(day))))

    def done_days(self, habit_id: int, start: date, end: date) -> set[date]:
        return {s2d(r["day"]) for r in self.db.query(
            "SELECT day FROM habit_logs WHERE habit_id=? AND day>=? AND day<=?", (habit_id, d2s(start), d2s(end)))}

    def streak(self, habit_id: int, today: date) -> int:
        """Ketma-ket kunlar. Bugun hali belgilanmagan bo'lsa, kechagidan hisoblanadi (seriya uzilmagan)."""
        done = self.done_days(habit_id, today - timedelta(days=400), today)
        d = today if today in done else today - timedelta(days=1)
        n = 0
        while d in done:
            n += 1
            d -= timedelta(days=1)
        return n

    def week_count(self, habit_id: int, today: date) -> int:
        monday = today - timedelta(days=today.weekday())
        return len(self.done_days(habit_id, monday, today))

    # ================= maqsadlar =================
    def add_goal(self, title: str, *, target: float | None = None, unit: str = "", deadline: str = "",
                 kind: str = "other", now: datetime | None = None) -> int:
        title = clip(title, 120)
        if not title:
            raise ValueError("bo'sh maqsad")
        cur = self.db.execute("INSERT INTO goals(title,kind,target,unit,deadline,created_ts) VALUES(?,?,?,?,?,?)",
                              (title, kind, target, clip(unit, 12), clip(deadline, 10), utc_iso(now or datetime.now(UTC))))
        return int(cur.lastrowid)

    def list_goals(self, status: str | None = "active"):
        if status:
            return self.db.query("SELECT * FROM goals WHERE status=? ORDER BY deadline='' , deadline, id", (status,))
        return self.db.query("SELECT * FROM goals ORDER BY id")

    def get_goal(self, gid: int):
        r = self.db.query("SELECT * FROM goals WHERE id=?", (gid,))
        return r[0] if r else None

    def set_goal_status(self, gid: int, status: str) -> bool:
        return self.db.execute("UPDATE goals SET status=? WHERE id=?", (status, gid)).rowcount > 0

    def set_goal_current(self, gid: int, value: float) -> bool:
        return self.db.execute("UPDATE goals SET current=? WHERE id=?", (value, gid)).rowcount > 0
