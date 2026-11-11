"""ConnectorCenter: FURQON va boshqa loyihalar o'rtasidagi ko'prik markazi.

- Sozlama faqat muhit o'zgaruvchilaridan: <NOM>_URL, <NOM>_BRIDGE_KEY (yoki umumiy FURQON_BRIDGE_KEY), <NOM>_USER_ID.
- Yuborish ishonchli: outbox + idem-kalit + backoff. Loyiha uxlab yotsa ham yo'qolmaydi.
- Hech narsa so'ramasdan yashirincha yuborilmaydi: AIOS sinxronlash /sync aios on|off bilan boshqariladi (standart: yoqilgan,
  chunki foydalanuvchi aynan shuni so'ragan), maxfiy so'zli yozuvlar (parol/token) hech qachon yuborilmaydi.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from datetime import datetime, timezone
from typing import Callable

from ..memory.textparse import has_secret
from .client import BridgeClient, Result
from .mirror import Mirror
from .outbox import Outbox
from .projects import PROJECTS, Project

log = logging.getLogger("furqon.connectors")
UTC = timezone.utc
SUMMARY_TTL_MIN = 180
BATCH = 25


def _h(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:14]


class Connector:
    def __init__(self, project: Project, client: BridgeClient):
        self.project, self.client = project, client

    @property
    def name(self) -> str:
        return self.project.name

    @property
    def configured(self) -> bool:
        return self.client.configured

    def ping(self) -> Result:
        return self.client.request("GET", "/api/furqon/ping")

    def summary(self) -> Result:
        return self.client.request("GET", "/api/furqon/summary")

    def call(self, action: str, payload: dict) -> Result:
        method, path = self.project.actions[action]
        if "{id}" in path:
            path = path.replace("{id}", str(int(payload.get("id", 0))))
        return self.client.request(method, path, payload)


class ConnectorCenter:
    def __init__(self, db, memory=None, life=None, env: dict | None = None, owner_id: int | None = None,
                 session=None, send: Callable[[str], None] | None = None, clients: dict | None = None):
        self.db, self.memory, self.life = db, memory, life
        self.outbox = Outbox(db)
        self.mirror = Mirror(self)
        self._send = send
        self._lock = threading.Lock()
        self.connectors: dict[str, Connector] = {}
        env = env or {}
        for name, proj in PROJECTS.items():
            if clients and name in clients:
                self.connectors[name] = Connector(proj, clients[name])
                continue
            up = name.upper()
            url = (env.get(f"{up}_URL") or "").strip()
            if not url:
                continue
            key = (env.get(f"{up}_BRIDGE_KEY") or env.get("FURQON_BRIDGE_KEY") or "").strip()
            user = (env.get(f"{up}_USER_ID") or "").strip() or (str(owner_id) if owner_id else "")
            self.connectors[name] = Connector(proj, BridgeClient(url, key, user, session=session))

    # ---------- umumiy ----------
    def set_sender(self, fn: Callable[[str], None]) -> None:
        self._send = fn

    def get(self, name: str) -> Connector | None:
        return self.connectors.get(name.lower())

    def any_configured(self) -> bool:
        return any(c.configured for c in self.connectors.values())

    def sync_on(self, name: str) -> bool:
        return (self.db.get_setting(f"sync_{name}", "on") or "on") == "on"

    def set_sync(self, name: str, on: bool) -> None:
        self.db.set_setting(f"sync_{name}", "on" if on else "off")

    def category(self) -> str:
        return (self.db.get_setting("aios_category", "FURQON") or "FURQON")[:40]

    # ---------- navbatga qo'yish ----------
    def sync_vocab(self) -> int:
        """Lug'atdagi (ma'nosi bor, maxfiy bo'lmagan) so'zlarni AIOS navbatiga qo'yadi. Qaytadan chaqirish zararsiz."""
        c = self.connectors.get("aios")
        if not (c and c.configured and self.sync_on("aios")):
            return 0
        n = 0
        cat = self.category()
        for r in self.db.query("SELECT * FROM vocab WHERE meaning!='' ORDER BY id LIMIT 3000"):
            if has_secret(f"{r['word']} {r['meaning']} {r['example']}"):
                continue
            item = {"w": r["word"], "tr": r["meaning"], "ex": r["example"], "pos": r["pos"]}
            idem = f"vocab:{r['norm']}:{_h(r['meaning'], r['example'], r['pos'], cat)}"
            if self.outbox.add("aios", "vocab.add", {"item": item, "category": cat}, idem):
                n += 1
        return n

    def sync_workouts(self) -> int:
        c = self.connectors.get("exercise")
        if not (c and c.configured and self.sync_on("exercise")):
            return 0
        n = 0
        for r in self.db.query("SELECT id, day, value, note FROM entries WHERE kind='workout' ORDER BY id DESC LIMIT 500"):
            payload = {"day": r["day"], "minutes": r["value"], "note": r["note"]}
            if self.outbox.add("exercise", "workout.add", payload, f"entry:{r['id']}"):
                n += 1
        return n

    def queue_task(self, title: str, date: str | None, start_time: str | None, duration_min: int | None = None) -> bool:
        payload = {"title": title, "date": date, "start_time": start_time, "duration_min": duration_min}
        return self.outbox.add("discipline", "task.add", payload, f"task:{_h(title, date, start_time)}")

    # ---------- yuborish ----------
    def flush(self, limit: int = 40) -> dict[str, int]:
        """Muddati kelgan outbox yozuvlarini yuboradi. Qaytaradi: {'sent':..,'retry':..,'dead':..}."""
        stats = {"sent": 0, "retry": 0, "dead": 0}
        if not self._lock.acquire(blocking=False):
            return stats
        try:
            for name, c in self.connectors.items():
                if not c.configured or c.client.breaker_open():
                    continue
                rows = self.outbox.due(name, limit)
                batchable = [r for r in rows if r["action"] in c.project.batch]
                single = [r for r in rows if r["action"] not in c.project.batch]
                by_cat: dict[str, list] = {}
                for r in batchable:
                    by_cat.setdefault(json.loads(r["payload"]).get("category", ""), []).append(r)
                for cat, group in by_cat.items():
                    for i in range(0, len(group), BATCH):
                        part = group[i:i + BATCH]
                        body = {"category": cat, "items": [json.loads(r["payload"])["item"] for r in part],
                                "idem": part[0]["idem"]}
                        res = c.call(part[0]["action"], body)
                        self._settle(part, res, stats)
                        if not res.ok and res.retryable:
                            break
                for r in single:
                    res = c.call(r["action"], json.loads(r["payload"]))
                    self._settle([r], res, stats)
                    if not res.ok and res.retryable:
                        break
            if stats["dead"]:
                self._notify(f"Ko'prik: {stats['dead']} ta yozuv yuborilmadi (qayta urinishlar tugadi). /connectors")
            return stats
        finally:
            self._lock.release()

    def _settle(self, rows, res: Result, stats: dict) -> None:
        for r in rows:
            if res.ok:
                self.outbox.mark_sent(r["id"])
                stats["sent"] += 1
            else:
                stats["dead" if self.outbox.mark_failed(r["id"], res.error, res.retryable) == "dead" else "retry"] += 1

    def _notify(self, text: str) -> None:
        if self._send:
            try:
                self._send(text)
            except Exception:  # noqa: BLE001
                log.exception("ko'prik xabari yuborilmadi")

    # ---------- xulosa (AI konteksti uchun) ----------
    def refresh_summaries(self, force: bool = False, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        for name, c in self.connectors.items():
            if not c.configured or c.client.breaker_open():
                continue
            raw = self.db.get_setting(f"conn_summary_{name}")
            if raw and not force:
                try:
                    ts = datetime.fromisoformat(json.loads(raw)["ts"])
                    if (now - ts).total_seconds() < SUMMARY_TTL_MIN * 60:
                        continue
                except Exception:  # noqa: BLE001
                    pass
            res = c.summary()
            if res.ok:
                self.db.set_setting(f"conn_summary_{name}",
                                    json.dumps({"ts": now.isoformat(), "data": res.data}, ensure_ascii=False))

    def summary_data(self, name: str) -> dict | None:
        raw = self.db.get_setting(f"conn_summary_{name}")
        try:
            return json.loads(raw)["data"] if raw else None
        except Exception:  # noqa: BLE001
            return None

    def context(self) -> str:
        lines = []
        a = self.summary_data("aios")
        if a:
            lines.append(f"AIOS: {a.get('words_total', '?')} so'z, bugun takrorlash kerak: {a.get('due', '?')}, "
                         f"streak: {a.get('streak', '?')}, XP: {a.get('xp', '?')}")
        d = self.summary_data("discipline")
        if d:
            lines.append(f"Discipline: bugun {d.get('done', '?')}/{d.get('total', '?')} vazifa bajarildi")
        dg = self.mirror.digest()
        base = ("Ulangan ilovalar: " + "; ".join(lines)) if lines else ""
        return (base + ("\n" if base and dg else "") + dg).strip()

    # ---------- matnlar ----------
    def status_text(self, live: bool = True) -> str:
        if not self.connectors:
            return ("Hech qaysi ilova ulanmagan.\n.env ga yozing: AIOS_URL, DISCIPLINE_URL (va FURQON_BRIDGE_KEY).\n"
                    "Yo'riqnoma: docs/STAGE7_CONNECTORS.md")
        out = ["Ulangan ilovalar:"]
        for name, c in self.connectors.items():
            oc = self.outbox.counts(name)
            if not c.configured:
                out.append(f"- {c.project.label}: URL bor, lekin kalit/foydalanuvchi yo'q")
                continue
            state = "tekshirilmadi"
            if live:
                r = c.ping()
                state = "ishlayapti" if r.ok else f"xato: {r.error}"
            sync = "yoqilgan" if self.sync_on(name) else "o'chirilgan"
            out.append(f"- {c.project.label} ({c.project.what}): {state}\n"
                       f"  navbat: {oc['pending']} kutmoqda, {oc['sent']} yuborildi, {oc['dead']} muvaffaqiyatsiz | sinxron: {sync}")
        return "\n".join(out)

    def short_status(self) -> str:
        if not self.connectors:
            return "Ilovalar: ulanmagan"
        parts = []
        for name, c in self.connectors.items():
            oc = self.outbox.counts(name)
            parts.append(f"{c.project.label} (navbat {oc['pending']})" if c.configured else f"{c.project.label} (sozlanmagan)")
        return "Ilovalar: " + ", ".join(parts)

    # ---------- Discipline ----------
    def add_task(self, title: str, date: str | None = None, start_time: str | None = None,
                 duration_min: int | None = None) -> str:
        c = self.connectors.get("discipline")
        if not (c and c.configured):
            return "Discipline ulanmagan (.env: DISCIPLINE_URL va FURQON_BRIDGE_KEY)."
        payload = {"title": title, "date": date, "start_time": start_time, "duration_min": duration_min}
        res = c.call("task.add", payload)
        if res.ok:
            t = res.data.get("task", {})
            dup = " (allaqachon bor edi)" if res.data.get("duplicate") else ""
            return f"Discipline'ga qo'shildi{dup}: «{t.get('title', title)}» #{t.get('id', '?')}"
        if res.retryable:
            self.queue_task(title, date, start_time, duration_min)
            return "Discipline hozir javob bermadi (uxlab yotgan bo'lishi mumkin). Navbatga qo'ydim, o'zim qayta yuboraman."
        return f"Discipline qabul qilmadi: {res.error}"

    def tasks_text(self, date: str | None = None) -> str:
        c = self.connectors.get("discipline")
        if not (c and c.configured):
            return "Discipline ulanmagan."
        res = c.client.request("GET", "/api/furqon/tasks" + (f"?date={date}" if date else ""))
        if not res.ok:
            return f"Discipline javob bermadi: {res.error}"
        tasks = res.data.get("tasks", [])
        if not tasks:
            return "Bugun vazifa yo'q."
        lines = [f"{'✔' if t.get('done') else '○'} #{t['id']} {t.get('start_time') or '':5} {t['title']}".replace("  ", " ")
                 for t in tasks]
        s = res.data.get("summary", {})
        return f"Vazifalar ({s.get('done', 0)}/{s.get('total', len(tasks))}):\n" + "\n".join(lines)

    def complete_task(self, task_id: int) -> str:
        c = self.connectors.get("discipline")
        if not (c and c.configured):
            return "Discipline ulanmagan."
        res = c.call("task.complete", {"id": task_id})
        if not res.ok:
            return f"Bajarilmadi: {res.error}"
        rw = res.data.get("reward", {})
        extra = f" +{rw.get('gained')} XP" if rw.get("gained") else ""
        return f"Bajarildi: «{res.data.get('task', {}).get('title', task_id)}»{extra}"

    # ---------- AIOS ----------
    def aios_text(self) -> str:
        c = self.connectors.get("aios")
        if not (c and c.configured):
            return "AIOS ulanmagan (.env: AIOS_URL va FURQON_BRIDGE_KEY)."
        res = c.summary()
        if not res.ok:
            return f"AIOS javob bermadi: {res.error}"
        d = res.data
        self.db.set_setting("conn_summary_aios", json.dumps({"ts": datetime.now(UTC).isoformat(), "data": d}, ensure_ascii=False))
        weak = d.get("weaknesses") or []
        wtxt = ("\nZaif joylar: " + ", ".join(str(w) for w in weak[:4])) if weak else ""
        return (f"AIOS: {d.get('words_total', 0)} so'z ({d.get('mastered', 0)} yodlangan)\n"
                f"Bugun takrorlash: {d.get('due', 0)} | Streak: {d.get('streak', 0)} kun | XP: {d.get('xp', 0)}{wtxt}")

    # ---------- fon ----------
    def tick(self) -> dict:
        if not self.any_configured():
            return {}
        out = {"queued_vocab": self.sync_vocab(), "queued_workouts": self.sync_workouts()}
        out.update(self.flush())
        self.refresh_summaries()
        try:
            out.update({f"mirror_{k}": v for k, v in self.mirror.pull_all().items()})
        except Exception:  # noqa: BLE001
            log.exception("mirror xatosi")
        return out

    def run_forever(self, stop: threading.Event, interval: float = 60.0) -> None:
        while not stop.wait(interval):
            try:
                self.tick()
            except Exception:  # noqa: BLE001
                log.exception("connectors tick xatosi")
