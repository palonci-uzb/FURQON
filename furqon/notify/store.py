"""Notification Center ma'lumotlar qatlami (qurilmalar, bildirishnomalar, budilniklar)."""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from ..db import Database, utcnow
from ..timeparse import next_due

FMT = "%Y-%m-%dT%H:%M:%SZ"
UTC = timezone.utc


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime(FMT)


def from_iso(s: str) -> datetime:
    return datetime.strptime(s, FMT).replace(tzinfo=UTC)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class NotifyStore:
    def __init__(self, db: Database):
        self.db = db

    # ================= qurilmalar =================
    def create_pair_code(self, ttl_min: int = 10, now: datetime | None = None) -> str:
        now = now or datetime.now(UTC)
        self.db.execute("DELETE FROM pair_codes WHERE expires < ? OR used=1", (iso(now),))
        for _ in range(20):
            code = f"{secrets.randbelow(10**6):06d}"
            try:
                self.db.execute("INSERT INTO pair_codes(code,expires) VALUES(?,?)",
                                (code, iso(now + timedelta(minutes=ttl_min))))
                return code
            except sqlite3.IntegrityError:
                continue
        raise RuntimeError("kod yaratib bo'lmadi")

    def consume_pair_code(self, code: str, now: datetime | None = None) -> bool:
        now = now or datetime.now(UTC)
        cur = self.db.execute("UPDATE pair_codes SET used=1 WHERE code=? AND used=0 AND expires>=?",
                              (code.strip(), iso(now)))
        return cur.rowcount == 1

    def register_device(self, name: str, platform: str, fcm_token: str | None) -> tuple[str, str]:
        """(device_id, token) qaytaradi. Token faqat shu yerda ochiq ko'rinadi, bazada hash."""
        device_id = uuid.uuid4().hex[:12]
        token = secrets.token_urlsafe(32)
        self.db.execute(
            "INSERT INTO devices(id,name,platform,token_hash,fcm_token,created_at,last_seen) VALUES(?,?,?,?,?,?,?)",
            (device_id, name[:60] or "Telefon", platform[:20] or "android", _hash(token),
             fcm_token or None, utcnow(), utcnow()),
        )
        return device_id, token

    def device_by_token(self, token: str) -> sqlite3.Row | None:
        rows = self.db.query("SELECT * FROM devices WHERE token_hash=? AND enabled=1", (_hash(token),))
        return rows[0] if rows else None

    def get_device(self, device_id: str) -> sqlite3.Row | None:
        rows = self.db.query("SELECT * FROM devices WHERE id=?", (device_id,))
        return rows[0] if rows else None

    def list_devices(self) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM devices WHERE enabled=1 ORDER BY created_at")

    def remove_device(self, device_id: str) -> bool:
        return self.db.execute("UPDATE devices SET enabled=0, fcm_token=NULL WHERE id=? AND enabled=1",
                               (device_id,)).rowcount == 1

    def touch_device(self, device_id: str, fcm_token: str | None = None, caps: dict | None = None) -> None:
        if fcm_token is not None:
            self.db.execute("UPDATE devices SET fcm_token=? WHERE id=?", (fcm_token or None, device_id))
        if caps is not None:
            old = self.caps(device_id)
            old.update({k: bool(v) for k, v in caps.items() if isinstance(k, str)})
            self.db.execute("UPDATE devices SET caps=? WHERE id=?", (json.dumps(old), device_id))
        self.db.execute("UPDATE devices SET last_seen=? WHERE id=?", (utcnow(), device_id))

    def caps(self, device_id: str) -> dict[str, bool]:
        d = self.get_device(device_id)
        try:
            return json.loads(d["caps"]) if d else {}
        except ValueError:
            return {}

    def clear_fcm(self, device_id: str, error: str = "") -> None:
        self.db.execute("UPDATE devices SET fcm_token=NULL, last_error=? WHERE id=?", (error[:200], device_id))

    def mark_push(self, device_id: str, ok: bool, error: str = "") -> None:
        if ok:
            self.db.execute("UPDATE devices SET last_push_ok=?, last_error='' WHERE id=?", (utcnow(), device_id))
        else:
            self.db.execute("UPDATE devices SET last_error=? WHERE id=?", (error[:200], device_id))

    # ================= bildirishnomalar =================
    def add_notification(self, title: str, due: datetime, body: str = "", kind: str = "reminder",
                         priority: str = "normal", source: str = "user", repeat: str = "",
                         target: str = "all", dedupe_key: str | None = None) -> int | None:
        try:
            cur = self.db.execute(
                "INSERT INTO notifications(created_at,kind,title,body,priority,source,due_at,repeat,target,dedupe_key) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (utcnow(), kind, title[:200], body[:1000], priority, source, iso(due), repeat, target, dedupe_key),
            )
            return int(cur.lastrowid)
        except sqlite3.IntegrityError:
            return None

    def get_notification(self, nid: int) -> sqlite3.Row | None:
        rows = self.db.query("SELECT * FROM notifications WHERE id=?", (nid,))
        return rows[0] if rows else None

    def due_notifications(self, now: datetime, limit: int = 50) -> list[sqlite3.Row]:
        return self.db.query(
            "SELECT * FROM notifications WHERE status='scheduled' AND due_at<=? "
            "AND (next_attempt_at IS NULL OR next_attempt_at<=?) ORDER BY due_at LIMIT ?",
            (iso(now), iso(now), limit))

    def set_status(self, nid: int, status: str, **fields: Any) -> None:
        cols = ["status=?"] + [f"{k}=?" for k in fields]
        self.db.execute(f"UPDATE notifications SET {', '.join(cols)} WHERE id=?", (status, *fields.values(), nid))

    def upcoming(self, limit: int = 15) -> list[sqlite3.Row]:
        return self.db.query(
            "SELECT * FROM notifications WHERE status='scheduled' AND kind='reminder' ORDER BY due_at LIMIT ?",
            (limit,))

    def cancel(self, nid: int) -> bool:
        return self.db.execute("UPDATE notifications SET status='cancelled' WHERE id=? AND status='scheduled'",
                               (nid,)).rowcount == 1

    def needs_nag(self, now: datetime, after_min: int, max_nag: int) -> list[sqlite3.Row]:
        cutoff = iso(now - timedelta(minutes=after_min))
        return self.db.query(
            "SELECT * FROM notifications WHERE status='sent' AND acked_at IS NULL AND nag_count<? "
            "AND (priority='high' OR kind='alarm') AND COALESCE(last_nag_at, sent_at)<=? ORDER BY id LIMIT 20",
            (max_nag, cutoff))

    def ack(self, nid: int, device_id: str | None = None) -> bool:
        return self.db.execute(
            "UPDATE notifications SET status='acked', acked_at=? WHERE id=? AND status IN ('sent','scheduled')",
            (utcnow(), nid)).rowcount == 1

    def pending_for_device(self, device_id: str, since: datetime, limit: int = 50) -> list[sqlite3.Row]:
        return self.db.query(
            "SELECT DISTINCT n.* FROM notifications n JOIN deliveries d ON d.notification_id=n.id "
            "WHERE d.device_id=? AND d.status IN ('queued','ok') AND n.status='sent' AND n.created_at>=? "
            "ORDER BY n.id LIMIT ?", (device_id, iso(since), limit))

    # ================= yetkazish jurnali =================
    def add_delivery(self, nid: int, device_id: str | None, channel: str, status: str, error: str = "") -> None:
        self.db.execute("INSERT INTO deliveries(notification_id,device_id,channel,status,ts,error) VALUES(?,?,?,?,?,?)",
                        (nid, device_id, channel, status, utcnow(), error[:300]))

    def deliveries_for(self, nid: int) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM deliveries WHERE notification_id=? ORDER BY id", (nid,))

    def cleanup(self, now: datetime, days: int = 30) -> None:
        old = iso(now - timedelta(days=days))
        self.db.execute("DELETE FROM deliveries WHERE ts<?", (old,))
        self.db.execute("DELETE FROM notifications WHERE status IN ('acked','expired','cancelled','failed','sent') "
                        "AND created_at<?", (old,))

    # ================= ilova sinxronlash =================
    def sync_snapshot(self, now: datetime, horizon_days: int = 14) -> dict[str, Any]:
        """Ilovaga beriladigan to'liq holat. `version` kontent xeshi: biror narsa o'zgarsa o'zgaradi."""
        alarms = [{"id": a["id"], "label": a["label"], "hour": a["hh"], "minute": a["mm"],
                   "repeat": a["repeat"], "snooze_min": a["snooze_min"], "next_fire": a["next_fire"]}
                  for a in self.list_alarms(only_enabled=True)]
        rows = self.db.query(
            "SELECT * FROM notifications WHERE status='scheduled' AND kind='reminder' AND due_at>=? AND due_at<=? "
            "ORDER BY due_at LIMIT 200", (iso(now), iso(now + timedelta(days=horizon_days))))
        reminders = [{"id": n["id"], "title": n["title"], "body": n["body"], "priority": n["priority"],
                      "due": n["due_at"], "repeat": n["repeat"]} for n in rows]
        raw = json.dumps({"a": alarms, "r": reminders}, sort_keys=True, ensure_ascii=False)
        return {"version": hashlib.sha1(raw.encode()).hexdigest()[:12], "alarms": alarms, "reminders": reminders}

    # ================= budilniklar =================
    def _bump(self) -> int:
        v = int(self.db.get_setting("alarms_version", "0") or 0) + 1
        self.db.set_setting("alarms_version", str(v))
        return v

    def alarms_version(self) -> int:
        return int(self.db.get_setting("alarms_version", "0") or 0)

    def add_alarm(self, hh: int, mm: int, repeat: str, label: str, first_fire: datetime,
                  snooze_min: int = 5) -> int:
        cur = self.db.execute(
            "INSERT INTO alarms(label,hh,mm,repeat,snooze_min,next_fire,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (label[:100], hh, mm, repeat, snooze_min, iso(first_fire), utcnow(), utcnow()))
        self._bump()
        return int(cur.lastrowid)

    def list_alarms(self, only_enabled: bool = False) -> list[sqlite3.Row]:
        q = "SELECT * FROM alarms" + (" WHERE enabled=1" if only_enabled else "") + " ORDER BY hh, mm, id"
        return self.db.query(q)

    def get_alarm(self, aid: int) -> sqlite3.Row | None:
        rows = self.db.query("SELECT * FROM alarms WHERE id=?", (aid,))
        return rows[0] if rows else None

    def delete_alarm(self, aid: int) -> bool:
        ok = self.db.execute("DELETE FROM alarms WHERE id=?", (aid,)).rowcount == 1
        if ok:
            self._bump()
        return ok

    def set_alarm_enabled(self, aid: int, enabled: bool, now_local: datetime | None = None) -> bool:
        a = self.get_alarm(aid)
        if not a:
            return False
        nxt = a["next_fire"]
        if enabled and now_local is not None:
            nxt = iso(self._first_fire(a["hh"], a["mm"], a["repeat"], now_local))
        self.db.execute("UPDATE alarms SET enabled=?, next_fire=?, updated_at=? WHERE id=?",
                        (1 if enabled else 0, nxt, utcnow(), aid))
        self._bump()
        return True

    @staticmethod
    def _first_fire(hh: int, mm: int, repeat: str, now_local: datetime) -> datetime:
        if repeat:
            return next_due(now_local, repeat, hh, mm)
        cand = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
        return cand if cand > now_local else cand + timedelta(days=1)

    def due_alarms(self, now: datetime) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM alarms WHERE enabled=1 AND next_fire IS NOT NULL AND next_fire<=?",
                             (iso(now),))

    def advance_alarm(self, a: sqlite3.Row, now_local: datetime) -> None:
        if a["repeat"]:
            nxt = next_due(now_local, a["repeat"], a["hh"], a["mm"])
            self.db.execute("UPDATE alarms SET next_fire=?, updated_at=? WHERE id=?", (iso(nxt), utcnow(), a["id"]))
        else:
            self.db.execute("UPDATE alarms SET enabled=0, next_fire=NULL, updated_at=? WHERE id=?",
                            (utcnow(), a["id"]))
        self._bump()
