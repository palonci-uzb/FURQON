"""Dispatcher: vaqti kelgan bildirishnomalarni qurilmalarga yetkazadi, qayta urinadi, eslatib turadi."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

from ..timeparse import next_due
from .push import FCMPush, NullPush
from .store import NotifyStore, from_iso, iso

log = logging.getLogger("furqon.notify")

UTC = timezone.utc
BACKOFF = [60, 120, 300, 900, 3600]       # soniya
EXPIRE_AFTER = timedelta(hours=48)
ALARM_GRACE = timedelta(hours=2)          # server uzoq o'chiq bo'lsa, eski budilnikni jiringlatmaymiz


class Dispatcher:
    def __init__(self, store: NotifyStore, push: FCMPush | NullPush, tz: ZoneInfo,
                 telegram: Callable[[str], None] | None = None,
                 nag_after_min: int = 5, nag_max: int = 3):
        self.store = store
        self.push = push
        self.tz = tz
        self.telegram = telegram
        self.nag_after_min = nag_after_min
        self.nag_max = nag_max
        self._lock = threading.Lock()

    # ---------- sozlamalar ----------
    def tg_fallback(self) -> bool:
        return self.store.db.get_setting("tg_fallback", "1") == "1"

    def _tg(self, text: str) -> bool:
        if not self.telegram:
            return False
        try:
            self.telegram(text)
            return True
        except Exception:  # noqa: BLE001
            log.exception("Telegram zaxira yuborilmadi")
            return False

    # ---------- yuborish ----------
    @staticmethod
    def payload(n, nag: bool = False) -> dict[str, str]:
        return {"id": str(n["id"]), "kind": n["kind"], "title": n["title"], "body": n["body"],
                "priority": n["priority"], "due": n["due_at"], "nag": "1" if nag else "0"}

    def _devices_for(self, n):
        devs = self.store.list_devices()
        if n["target"] == "no_local_alarm":
            devs = [d for d in devs if not self.store.caps(d["id"]).get("exact_alarm")]
        return devs

    def _deliver(self, n, nag: bool = False) -> tuple[int, int, list[str]]:
        """(muvaffaqiyatli, jami, xatolar)"""
        devs = self._devices_for(n)
        ok_n, errs = 0, []
        data = self.payload(n, nag)
        high = n["priority"] == "high" or n["kind"] == "alarm"
        for d in devs:
            if d["fcm_token"] and self.push.configured:
                r = self.push.send(d["fcm_token"], data, high)
                if r.ok:
                    ok_n += 1
                    self.store.add_delivery(n["id"], d["id"], "fcm", "ok")
                    self.store.mark_push(d["id"], True)
                else:
                    errs.append(f"{d['name']}: {r.error}")
                    self.store.add_delivery(n["id"], d["id"], "fcm", "failed", r.error)
                    self.store.mark_push(d["id"], False, r.error)
                    if r.invalid_token:
                        self.store.clear_fcm(d["id"], r.error)
            else:
                # FCM yo'q: qurilma /pending orqali o'zi oladi
                self.store.add_delivery(n["id"], d["id"], "pull", "queued")
                ok_n += 1
        return ok_n, len(devs), errs

    def _process(self, n, now: datetime) -> str:
        nid = n["id"]
        due = from_iso(n["due_at"])
        if now - due > EXPIRE_AFTER:
            self.store.set_status(nid, "expired")
            self._spawn_next(n, now)     # takrorlanuvchi eslatma uzilib qolmasligi uchun
            return "expired"

        ok_n, total, errs = self._deliver(n)
        missed = now - due > timedelta(minutes=10)
        label = n["title"] + (" (o'tkazib yuborilgan)" if missed else "")

        if total == 0 and self.store.list_devices():
            # Qurilmalar bor, lekin hammasi mahalliy budilnik bilan o'zi hal qiladi
            self.store.set_status(nid, "skipped", last_error="mahalliy budilnik")
            result = "skipped"
        elif total == 0:
            # Qurilma ulanmagan: Telegram yagona kanal
            sent = self._tg(f"🔔 {label}" + (f"\n{n['body']}" if n["body"] else ""))
            self.store.add_delivery(nid, None, "telegram", "ok" if sent else "failed")
            self.store.set_status(nid, "sent", sent_at=iso(now), tg_sent=1 if sent else 0,
                                  last_error="" if sent else "qurilma va Telegram yo'q")
            result = "sent_tg"
        elif ok_n > 0:
            self.store.set_status(nid, "sent", sent_at=iso(now), attempts=n["attempts"] + 1, last_error="")
            result = "sent"
        else:
            attempts = n["attempts"] + 1
            err = "; ".join(errs)[:300]
            tg_sent = n["tg_sent"]
            if not tg_sent and self.tg_fallback():
                if self._tg(f"⚠ Ilovaga yetkazib bo'lmadi: {label}\n{err}"):
                    tg_sent = 1
                    self.store.add_delivery(nid, None, "telegram", "ok")
            if attempts >= len(BACKOFF):
                self.store.set_status(nid, "failed", attempts=attempts, last_error=err, tg_sent=tg_sent)
                result = "failed"
            else:
                nxt = now + timedelta(seconds=BACKOFF[attempts - 1])
                self.store.set_status(nid, "scheduled", attempts=attempts, last_error=err, tg_sent=tg_sent,
                                      next_attempt_at=iso(nxt))
                result = "retry"

        self._spawn_next(n, now)
        return result

    def _spawn_next(self, n, now: datetime) -> None:
        """Takrorlanuvchi eslatmaning keyingi nusxasini yaratadi (faqat bir marta, dedupe orqali)."""
        if not n["repeat"] or n["kind"] != "reminder":
            return
        local_due = from_iso(n["due_at"]).astimezone(self.tz)
        nxt = next_due(max(local_due, now.astimezone(self.tz)), n["repeat"], local_due.hour, local_due.minute)
        self.store.add_notification(n["title"], nxt, n["body"], n["kind"], n["priority"], n["source"],
                                    n["repeat"], n["target"], dedupe_key=f"rep:{n['title']}:{n['repeat']}:{iso(nxt)}")

    def push_sync(self) -> int:
        """Budilniklar o'zgarganda qurilmalarga 'sync' signali (ilova /sync ni chaqiradi)."""
        n = 0
        version = self.store.sync_snapshot(datetime.now(UTC))["version"]
        for d in self.store.list_devices():
            if d["fcm_token"] and self.push.configured:
                r = self.push.send(d["fcm_token"], {"kind": "sync", "version": version}, high=False)
                if r.invalid_token:
                    self.store.clear_fcm(d["id"], r.error)
                n += 1 if r.ok else 0
        return n

    # ---------- budilniklar ----------
    def _fire_alarms(self, now: datetime) -> int:
        count = 0
        for a in self.store.due_alarms(now):
            fire = from_iso(a["next_fire"])
            if now - fire <= ALARM_GRACE:
                title = a["label"] or f"Budilnik {a['hh']:02d}:{a['mm']:02d}"
                # Mahalliy budilnikni qo'llaydigan qurilmalar o'zi jiringlatadi; qolganlarga push zaxira
                self.store.add_notification(title, fire, "", "alarm", "high", "alarm", "", "no_local_alarm",
                                            dedupe_key=f"alarm:{a['id']}:{a['next_fire']}")
                count += 1
            self.store.advance_alarm(a, now.astimezone(self.tz))
        return count

    # ---------- eslatib turish ----------
    def _nag(self, now: datetime) -> int:
        count = 0
        for n in self.store.needs_nag(now, self.nag_after_min, self.nag_max):
            ok_n, total, _ = self._deliver(n, nag=True)
            self.store.set_status(n["id"], "sent", nag_count=n["nag_count"] + 1, last_nag_at=iso(now))
            if self.tg_fallback() and total > 0:
                self._tg(f"🔁 Tasdiqlanmadi ({n['nag_count'] + 1}/{self.nag_max}): {n['title']}")
            count += 1
        return count

    # ---------- asosiy aylanish ----------
    def tick(self, now: datetime | None = None) -> dict[str, int]:
        now = now or datetime.now(UTC)
        stats = {"alarms": 0, "sent": 0, "sent_tg": 0, "retry": 0, "failed": 0, "expired": 0, "skipped": 0, "nag": 0}
        if not self._lock.acquire(blocking=False):
            return {"skipped": 1}
        try:
            stats["alarms"] = self._fire_alarms(now)
            for n in self.store.due_notifications(now):
                try:
                    stats[self._process(n, now)] += 1
                except Exception:  # noqa: BLE001
                    log.exception("bildirishnoma #%s ishlovida xato", n["id"])
                    self.store.set_status(n["id"], "failed", last_error="ichki xato")
                    stats["failed"] += 1
            stats["nag"] = self._nag(now)
            if now.minute == 0:
                self.store.cleanup(now)
        finally:
            self._lock.release()
        return stats

    def run_forever(self, stop: threading.Event, interval: float = 30.0) -> None:
        while not stop.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001
                log.exception("dispatcher aylanishida xato")
            stop.wait(interval)
