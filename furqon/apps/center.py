"""Kuzatiladigan ilovalar: ro'yxat (qaysi ilova ko'rinadi, ochiladi, kuzatiladi) va foydalanish statistikasi.
Maxfiylik: telefon faqat shu ro'yxatdagi (watch=1) ilovalar vaqtini yuboradi, server ham boshqasini qabul qilmaydi."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
PKG_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")
URL_RE = re.compile(r"^https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(:\d{1,5})?(/[^\s]{0,200})?$")
MAX_APPS = 30
MAX_ITEMS = 60


class AppsError(ValueError):
    pass


def fmt_min(sec: int) -> str:
    m = round(sec / 60)
    if m < 60:
        return f"{m} daq"
    return f"{m // 60} soat" + (f" {m % 60} daq" if m % 60 else "")


class AppsCenter:
    def __init__(self, db, tz, defaults: list[dict] | None = None):
        self.db, self.tz, self.defaults = db, tz, defaults or []

    def _today(self) -> str:
        return datetime.now(self.tz).date().isoformat()

    # ---------- ro'yxat ----------
    def seed(self) -> None:
        """Bo'sh ro'yxatga standart ilovalarni qo'shadi (bir marta). Keyin faqat siz o'zgartirasiz."""
        if self.db.query("SELECT 1 FROM watch_apps LIMIT 1") or self.db.get_setting("apps_seeded") == "1":
            return
        for d in self.defaults:
            try:
                self.add(d["label"], d.get("package", ""), d.get("url", ""))
            except AppsError:
                pass
        self.db.set_setting("apps_seeded", "1")

    def all(self) -> list[dict]:
        self.seed()
        return [dict(r) for r in self.db.query("SELECT id,label,package,url,watch,launch FROM watch_apps ORDER BY id")]

    def all_with_usage(self) -> list[dict]:
        """Ilova ekrani uchun: ro'yxat + bugungi soniya va haftalik o'rtacha (soniya/kun)."""
        rows = self.all()
        today = self._today()
        week = (datetime.now(self.tz).date() - timedelta(days=6)).isoformat()
        t, w = self._by_label(today), self._by_label(week)
        for r in rows:
            r["today_sec"] = t.get(r["label"], {}).get("sec", 0)
            r["today_opens"] = t.get(r["label"], {}).get("opens", 0)
            r["week_avg_sec"] = w.get(r["label"], {}).get("sec", 0) // 7
        return rows

    def add(self, label: str, target: str, url: str = "") -> dict:
        label = " ".join((label or "").split())[:30]
        target = (target or "").strip()
        package = ""
        if target.startswith("https://"):
            url = target
        elif target:
            package = target
        if not label:
            raise AppsError("Nomi kerak")
        if package and not PKG_RE.match(package):
            raise AppsError("Paket nomi noto'g'ri (masalan uz.growup.app)")
        if url and not URL_RE.match(url):
            raise AppsError("Havola https:// bilan boshlanishi kerak")
        if not package and not url:
            raise AppsError("Paket nomi yoki https havola kerak")
        if len(self.db.query("SELECT id FROM watch_apps")) >= MAX_APPS:
            raise AppsError(f"Ko'pi bilan {MAX_APPS} ta ilova")
        if self.db.query("SELECT 1 FROM watch_apps WHERE label=?", (label,)):
            raise AppsError(f"«{label}» allaqachon bor")
        self.db.execute("INSERT INTO watch_apps(label,package,url,created) VALUES(?,?,?,?)",
                        (label, package, url, datetime.now(UTC).isoformat(timespec="seconds")))
        return {"label": label, "package": package, "url": url}

    def remove(self, label: str) -> bool:
        n = self.db.execute("DELETE FROM watch_apps WHERE label=?", ((label or "").strip(),)).rowcount
        return n > 0

    def set_watch(self, label: str, on: bool) -> bool:
        return self.db.execute("UPDATE watch_apps SET watch=? WHERE label=?", (1 if on else 0, (label or "").strip())).rowcount > 0

    # ---------- statistika ----------
    def record_usage(self, device_id: str, day: str, items) -> int:
        """Telefon yuborgan statistikani saqlaydi. Faqat kuzatiladigan paketlar, aqlga sig'adigan qiymatlar."""
        try:
            d = datetime.fromisoformat(str(day)).date()
        except ValueError:
            raise AppsError("Sana noto'g'ri")
        today = datetime.now(self.tz).date()
        if d > today or d < today - timedelta(days=3):
            raise AppsError("Sana oralig'idan tashqarida")
        watched = {r["package"] for r in self.db.query("SELECT package FROM watch_apps WHERE watch=1 AND package!=''")}
        saved = 0
        for it in (items if isinstance(items, list) else [])[:MAX_ITEMS]:
            if not isinstance(it, dict):
                continue
            pkg = str(it.get("package", ""))
            try:
                sec, opens = int(it.get("seconds", 0)), int(it.get("opens", 0))
            except (TypeError, ValueError):
                continue
            if pkg not in watched or not (0 <= sec <= 86400) or not (0 <= opens <= 5000):
                continue
            last = str(it.get("last", ""))[:25] or None
            self.db.execute("INSERT OR REPLACE INTO app_usage(day,device_id,package,seconds,opens,last_used) VALUES(?,?,?,?,?,?)",
                            (d.isoformat(), device_id, pkg, sec, opens, last))
            saved += 1
        return saved

    def _by_label(self, since: str) -> dict[str, dict]:
        rows = self.db.query(
            "SELECT w.label, SUM(u.seconds) sec, SUM(u.opens) opens, COUNT(DISTINCT u.day) days FROM watch_apps w "
            "LEFT JOIN app_usage u ON u.package=w.package AND u.day>=? WHERE w.watch=1 GROUP BY w.id", (since,))
        return {r["label"]: {"sec": int(r["sec"] or 0), "opens": int(r["opens"] or 0), "days": int(r["days"] or 0)} for r in rows}

    def usage_text(self) -> str:
        self.seed()
        today = self._today()
        week = (datetime.now(self.tz).date() - timedelta(days=6)).isoformat()
        t, w = self._by_label(today), self._by_label(week)
        if not w:
            return "Kuzatiladigan ilova yo'q. /apps add <nom> <paket yoki https-havola>"
        lines = []
        for label in w:
            ts = t.get(label, {"sec": 0, "opens": 0})
            ws = w[label]
            avg = f", haftada o'rtacha {fmt_min(ws['sec'] // 7)}/kun" if ws["sec"] else ""
            lines.append(f"• {label}: bugun {fmt_min(ts['sec']) if ts['sec'] else 'ochilmadi'}"
                         + (f" ({ts['opens']} marta)" if ts["opens"] else "") + avg)
        has_data = any(v["sec"] for v in w.values())
        tail = "" if has_data else ("\nHali ma'lumot yo'q: telefonda «Foydalanish statistikasi» ruxsatini bering "
                                    "(ilova > Sozlamalar > Ruxsatlar).")
        return "📊 Ilovalar (kuzatuv):\n" + "\n".join(lines) + tail

    def context(self) -> str:
        """AI uchun qisqa kontekst: egasi ilovalarni qancha ishlatgani (tahlil va maslahat uchun)."""
        w = self._by_label((datetime.now(self.tz).date() - timedelta(days=6)).isoformat())
        if not any(v["sec"] for v in w.values()):
            return ""
        t = self._by_label(self._today())
        parts = [f"{k}: bugun {fmt_min(t.get(k, {}).get('sec', 0))}, haftalik o'rtacha {fmt_min(v['sec'] // 7)}/kun" for k, v in w.items()]
        return "Ilova foydalanishi (kuzatuv): " + "; ".join(parts)

    def list_text(self) -> str:
        rows = self.all()
        if not rows:
            return "Ro'yxat bo'sh. /apps add <nom> <paket yoki https-havola>"
        out = []
        for r in rows:
            where = r["package"] or r["url"]
            out.append(f"• {r['label']} ({where}) {'👁 kuzatiladi' if r['watch'] else '— kuzatilmaydi'}")
        return ("📱 FURQON ilovalari:\n" + "\n".join(out)
                + "\n\n/apps add <nom> <paket|https-havola> · /apps del <nom> · /apps watch|unwatch <nom> · /usage")
