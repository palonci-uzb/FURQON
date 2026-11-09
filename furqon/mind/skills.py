"""Skill'lar: o'zingiz (yoki FURQON taklifi bilan) yaratadigan buyruqlar zanjiri.
Xavfsizlik: skill faqat RO'YXATDAGI mavjud buyruqlardan iborat (kod emas), faqat siz `/s nom` yozganda ishlaydi,
hech qachon o'zi yoki jadval bo'yicha ishga tushmaydi, ichida boshqa skill, /control, ekran rasmi yo'q."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
ALLOWED = {
    "/today", "/week", "/tasks", "/aiosinfo", "/status", "/inbox", "/goals", "/habits", "/memory", "/vocab",
    "/alarms", "/reminders", "/devices", "/brain", "/character", "/lessons", "/log", "/mood", "/sleep", "/energy",
    "/phone", "/connectors", "/phonelog", "/known",
}
MAX_STEPS = 6
NAME_RE = re.compile(r"^[a-z0-9_]{2,20}$")
GAP_S = 300


class SkillError(ValueError):
    pass


def parse_steps(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"[;\n]+", text or "") if s.strip()]


def validate(name: str, steps: list[str]) -> tuple[str, list[str]]:
    name = (name or "").strip().lower().lstrip("/!")
    if not NAME_RE.match(name):
        raise SkillError("nom 2-20 ta kichik lotin harf, raqam yoki _ bo'lsin")
    if not steps:
        raise SkillError("kamida bitta qadam kerak")
    if len(steps) > MAX_STEPS:
        raise SkillError(f"{MAX_STEPS} tadan ko'p qadam mumkin emas")
    clean = []
    for st in steps:
        st = " ".join(st.split())[:200]
        cmd, _, arg = st.partition(" ")
        cmd = cmd.lower()
        if cmd not in ALLOWED:
            raise SkillError(f"«{cmd}» skill ichida ruxsat etilmagan")
        if cmd == "/phone" and arg.lower().split(" ")[0] in ("screenshot", "skrinshot"):
            raise SkillError("ekran rasmi skill ichida mumkin emas (har safar alohida tasdiq kerak)")
        clean.append(f"{cmd} {arg}".strip())
    return name, clean


class Skills:
    def __init__(self, db):
        self.db = db

    def create(self, name: str, steps: list[str]) -> str:
        name, clean = validate(name, steps)
        self.db.execute("INSERT INTO skills(name,steps,created) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET steps=excluded.steps",
                        (name, json.dumps(clean, ensure_ascii=False), datetime.now(UTC).isoformat(timespec="seconds")))
        return name

    def get(self, name: str):
        r = self.db.query("SELECT * FROM skills WHERE name=?", ((name or "").strip().lower().lstrip("/!"),))
        return r[0] if r else None

    def steps(self, name: str) -> list[str] | None:
        r = self.get(name)
        return json.loads(r["steps"]) if r else None

    def used(self, name: str) -> None:
        self.db.execute("UPDATE skills SET uses=uses+1 WHERE name=?", (name,))

    def delete(self, name: str) -> bool:
        return self.db.execute("DELETE FROM skills WHERE name=?", ((name or "").strip().lower().lstrip("/!"),)).rowcount == 1

    def all(self):
        return self.db.query("SELECT * FROM skills ORDER BY name")

    def text(self) -> str:
        rows = self.all()
        if not rows:
            return ("Skill yo'q. Yaratish: /skill new tong = /today; /tasks; /aiosinfo\n"
                    "Ishga tushirish: /s tong  (yoki !tong)")
        out = ["Skill'lar:"]
        for r in rows:
            out.append(f"• {r['name']} ({r['uses']} marta): " + " → ".join(json.loads(r["steps"])))
        out.append("\nIshga tushirish: /s <nom>. O'chirish: /skill del <nom>")
        return "\n".join(out)

    # ---------- takrorlanuvchi ketma-ketlikni sezish ----------
    def log_cmd(self, cmd: str, now: datetime | None = None) -> None:
        if cmd not in ALLOWED:
            return
        now = now or datetime.now(UTC)
        self.db.execute("INSERT INTO cmd_log(ts,cmd) VALUES(?,?)", (now.isoformat(timespec="seconds"), cmd))
        self.db.execute("DELETE FROM cmd_log WHERE id < (SELECT MAX(id) FROM cmd_log) - 1500")

    def suggestion(self, now: datetime | None = None) -> str | None:
        """Oxirgi ikki buyruq (5 daqiqa ichida) tarixda >=3 marta ketma-ket kelgan bo'lsa, skill taklif qiladi (bir marta)."""
        rows = self.db.query("SELECT ts, cmd FROM cmd_log ORDER BY id DESC LIMIT 400")
        rows = list(reversed(rows))
        if len(rows) < 2:
            return None
        pairs: dict[str, int] = {}
        for a, b in zip(rows, rows[1:]):
            gap = (datetime.fromisoformat(b["ts"]) - datetime.fromisoformat(a["ts"])).total_seconds()
            if 0 <= gap <= GAP_S and a["cmd"] != b["cmd"]:
                pairs[f"{a['cmd']}>{b['cmd']}"] = pairs.get(f"{a['cmd']}>{b['cmd']}", 0) + 1
        last = rows[-2:]
        gap = (datetime.fromisoformat(last[1]["ts"]) - datetime.fromisoformat(last[0]["ts"])).total_seconds()
        sig = f"{last[0]['cmd']}>{last[1]['cmd']}"
        if not (0 <= gap <= GAP_S) or pairs.get(sig, 0) < 3:
            return None
        if self.db.query("SELECT 1 FROM skill_hints WHERE sig=? AND shown=1", (sig,)):
            return None
        for s in self.all():
            if json.loads(s["steps"]) == [last[0]["cmd"], last[1]["cmd"]]:
                return None
        a, b = sig.split(">")
        for k in (sig, f"{b}>{a}"):          # teskari juftlik uchun ham qayta taklif qilmaymiz
            self.db.execute("INSERT OR REPLACE INTO skill_hints(sig,shown) VALUES(?,1)", (k,))
        return (f"Maslahat: siz {a} va {b} ni tez-tez ketma-ket yozyapsiz ({pairs[sig]} marta). "
                f"Bitta skill qilaymi?\n/skill new tong = {a}; {b}\nKeyin shunchaki /s tong")
