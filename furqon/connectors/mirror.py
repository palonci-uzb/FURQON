"""Zaxira nusxa va to'liq kuzatuv: Discipline/Grow Up'dagi FAQAT egasining ma'lumoti (ko'prik orqali).

Har bir loyiha uchun ikki nusxa FURQON bazasida saqlanadi: oxirgi (latest) va oldingi (prev).
Loyiha saytlari uxlab yotganda ham FURQON o'z nusxasidan javob bera oladi.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime

PULL_EVERY_H = 20
SKILL_ORDER = ("Reading", "Listening", "Writing", "Speaking")


class Mirror:
    def __init__(self, center):
        self.cc, self.db = center, center.db

    # ---------- zaxira ----------
    def pull(self, name: str) -> tuple[bool, str]:
        c = self.cc.connectors.get(name)
        if not (c and c.configured):
            return False, f"{name} ulanmagan"
        res = c.client.request("GET", "/api/furqon/export")
        if not res.ok:
            return False, res.error
        data = res.data.get("data")
        if not isinstance(data, (dict, list)) or not data:
            return False, "bo'sh javob"
        old = self.db.get_setting(f"mirror_{name}_latest")
        if old:
            self.db.set_setting(f"mirror_{name}_prev", old)
        self.db.set_setting(f"mirror_{name}_latest",
                            json.dumps({"ts": datetime.now(UTC).isoformat(), "data": data}, ensure_ascii=False))
        return True, f"{len(json.dumps(data))//1024} KB"

    def pull_all(self, force: bool = False) -> dict:
        out = {}
        for name, c in self.cc.connectors.items():
            if not c.configured or c.client.breaker_open() or name == "exercise":
                continue
            m = self.latest(name)
            if m and not force:
                try:
                    if (datetime.now(UTC) - datetime.fromisoformat(m["ts"])).total_seconds() < PULL_EVERY_H * 3600:
                        continue
                except Exception:  # noqa: BLE001
                    pass
            out[name] = self.pull(name)[0]
        return out

    def latest(self, name: str) -> dict | None:
        raw = self.db.get_setting(f"mirror_{name}_latest")
        try:
            return json.loads(raw) if raw else None
        except Exception:  # noqa: BLE001
            return None

    def status_text(self, live: bool = True) -> str:
        if live:
            self.pull_all(force=True)
        lines = []
        for name in ("discipline", "aios"):
            if name not in self.cc.connectors:
                continue
            m = self.latest(name)
            lines.append(f"{name}: " + (f"nusxa {m['ts'][:16].replace('T', ' ')} UTC" if m else "nusxa hali yo'q"))
        return "Zaxira (FURQON'dagi ikki nusxa):\n" + "\n".join(lines) if lines else "Ulangan ilova yo'q."

    # ---------- Discipline hisoboti ----------
    def discipline_report(self, days: int = 7) -> str:
        c = self.cc.connectors.get("discipline")
        if not (c and c.configured):
            return "Discipline ulanmagan."
        res = c.client.request("GET", f"/api/furqon/history?days={max(1, min(60, days))}")
        if not res.ok:
            return f"Discipline javob bermadi: {res.error}"
        d = res.data
        lines = [f"Discipline, oxirgi {len(d['days'])} kun: {d['done']}/{d['total']} bajarildi ({d['percent']}%)"]
        for day in d["days"]:
            if not day["total"]:
                lines.append(f"{day['date']}: vazifa yo'q")
                continue
            miss = day.get("missed") or day.get("pending") or []
            tag = "kutilmoqda" if "pending" in day else "bajarilmadi"
            lines.append(f"{day['date']}: {day['done']}/{day['total']} ({day['percent']}%)"
                         + (f"; {tag}: " + ", ".join(miss[:6]) if miss else ""))
        return "\n".join(lines)

    # ---------- Grow Up natijalari ----------
    def results_text(self) -> str:
        c = self.cc.connectors.get("aios")
        if not (c and c.configured):
            return "Grow Up ulanmagan."
        h = c.client.request("GET", "/api/furqon/history?limit=10")
        r = c.client.request("GET", "/api/furqon/results")
        if not h.ok:
            return f"Grow Up javob bermadi: {h.error}"
        out = []
        manual = (r.data.get("results") if r.ok else None) or []
        for sk in SKILL_ORDER:
            last = [x for x in manual if x.get("skill") == sk]
            if last:
                x = sorted(last, key=lambda z: (z.get("date", ""), z.get("ts", 0)))[-1]
                out.append(f"{sk}: oxirgi test {x['date']} - {x['score']}" + (f" (band {x['band']})" if x.get("band") is not None else ""))
        hist = h.data.get("history", [])
        if hist:
            x = hist[0]
            out.append(f"Ilovadagi oxirgi mashq: {x['date']} {x.get('title') or x['mode']} - {x['correct']}/{x['total']} ({x['percent']}%)")
            for y in hist[1:5]:
                out.append(f"  {y['date']} {y.get('title') or y['mode']}: {y['correct']}/{y['total']} ({y['percent']}%)")
        wk = h.data.get("weaknesses") or []
        if wk:
            out.append("Zaif joylar: " + ", ".join(str(w.get("type", w) if isinstance(w, dict) else w) for w in wk[:5]))
        return "\n".join(out) or "Hali natija yo'q. Yozish: /natija Listening 31 7.0"

    def add_result(self, skill: str, score: float, band: float | None, note: str = "") -> str:
        c = self.cc.connectors.get("aios")
        if not (c and c.configured):
            return "Grow Up ulanmagan."
        payload = {"skill": skill, "score": score, "band": band, "note": note}
        res = c.client.request("POST", "/api/furqon/results", payload)
        return (f"Grow Up'ga yozildi: {skill} {score}" + (f" (band {band})" if band is not None else "")) if res.ok else f"Yozilmadi: {res.error}"

    # ---------- AI konteksti (qisqa) ----------
    def digest(self) -> str:
        parts = []
        m = self.latest("aios")
        if m and isinstance(m["data"], dict):
            log = m["data"].get("results_log") or []
            for sk in SKILL_ORDER[:2]:
                xs = [x for x in log if x.get("skill") == sk]
                if xs:
                    x = sorted(xs, key=lambda z: (z.get("date", ""), z.get("ts", 0)))[-1]
                    parts.append(f"oxirgi {sk} testi {x['date']}: {x['score']}" + (f" (band {x['band']})" if x.get("band") is not None else ""))
        m = self.latest("discipline")
        if m and isinstance(m["data"], dict):
            tasks = m["data"].get("tasks") or []
            last7 = sorted({t["planned_date"] for t in tasks if t.get("planned_date")})[-7:]
            sel = [t for t in tasks if t.get("planned_date") in last7]
            if sel:
                parts.append(f"Discipline oxirgi {len(last7)} faol kun: {sum(1 for t in sel if t.get('done'))}/{len(sel)} bajarilgan")
        return ("Zaxiradan: " + "; ".join(parts)) if parts else ""
