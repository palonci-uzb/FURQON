"""Qurilma boshqaruvi jadvallari: ruxsatlar va buyruqlar jurnali."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

UTC = timezone.utc


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="seconds")


def parse(s: str) -> datetime:
    return datetime.fromisoformat(s)


class ControlStore:
    def __init__(self, db):
        self.db = db

    # ---- ruxsatlar ----
    def ctl(self, device_id: str) -> dict:
        self.db.execute("INSERT OR IGNORE INTO device_control(device_id) VALUES(?)", (device_id,))
        r = self.db.query("SELECT * FROM device_control WHERE device_id=?", (device_id,))[0]
        return {"allowed": bool(r["allowed"]), "screenshot": bool(r["screenshot"]), "alias": r["alias"]}

    def set_flag(self, device_id: str, field: str, value: bool) -> None:
        assert field in ("allowed", "screenshot")
        self.ctl(device_id)
        self.db.execute(f"UPDATE device_control SET {field}=? WHERE device_id=?", (1 if value else 0, device_id))
        if field == "allowed" and not value:
            self.db.execute("UPDATE device_control SET screenshot=0 WHERE device_id=?", (device_id,))

    def set_alias(self, device_id: str, alias: str) -> None:
        self.ctl(device_id)
        self.db.execute("UPDATE device_control SET alias=? WHERE device_id=?", (alias[:30], device_id))

    def revoke_all(self) -> None:
        self.db.execute("UPDATE device_control SET allowed=0, screenshot=0")

    # ---- buyruqlar ----
    def add(self, device_id: str, action: str, params: dict, source: str, status: str, ttl_s: int,
            now: datetime | None = None) -> int:
        now = now or datetime.now(UTC)
        cur = self.db.execute(
            "INSERT INTO device_commands(device_id,action,params,source,status,created,expires) VALUES(?,?,?,?,?,?,?)",
            (device_id, action, json.dumps(params, ensure_ascii=False), source, status, iso(now),
             iso(now + timedelta(seconds=ttl_s))))
        return int(cur.lastrowid)

    def get(self, cid: int):
        r = self.db.query("SELECT * FROM device_commands WHERE id=?", (cid,))
        return r[0] if r else None

    def set_status(self, cid: int, status: str, result: str = "", now: datetime | None = None, maxlen: int = 300,
                   **extra) -> None:
        now = now or datetime.now(UTC)
        sets, args = ["status=?"], [status]
        if result:
            sets.append("result=?")
            args.append(result[:maxlen])
        if status in ("done", "failed", "denied", "expired", "cancelled"):
            sets.append("done_ts=?")
            args.append(iso(now))
        for k, v in extra.items():
            sets.append(f"{k}=?")
            args.append(v)
        self.db.execute(f"UPDATE device_commands SET {', '.join(sets)} WHERE id=?", (*args, cid))

    def activate(self, cid: int, ttl_s: int, now: datetime | None = None) -> None:
        """Tasdiqdan keyin: navbatga qo'yadi va amal qilish muddatini shu paytdan boshlaydi."""
        now = now or datetime.now(UTC)
        self.db.execute("UPDATE device_commands SET status='queued', expires=? WHERE id=? AND status='awaiting'",
                        (iso(now + timedelta(seconds=ttl_s)), cid))

    def queued_for(self, device_id: str, now: datetime | None = None):
        now = iso(now or datetime.now(UTC))
        return self.db.query(
            "SELECT * FROM device_commands WHERE device_id=? AND status IN ('queued','sent') AND expires>? ORDER BY id",
            (device_id, now))

    def expire(self, now: datetime | None = None, confirm_ttl_s: int = 300) -> int:
        now = now or datetime.now(UTC)
        n = self.db.execute(
            "UPDATE device_commands SET status='expired', done_ts=? WHERE status IN ('queued','sent') AND expires<=?",
            (iso(now), iso(now))).rowcount
        n += self.db.execute(
            "UPDATE device_commands SET status='cancelled', done_ts=?, result='tasdiqlanmadi' "
            "WHERE status='awaiting' AND created<=?", (iso(now), iso(now - timedelta(seconds=confirm_ttl_s)))).rowcount
        return n

    def cancel_open(self, device_id: str | None = None) -> int:
        sql = "UPDATE device_commands SET status='cancelled', done_ts=?, result='to`xtatildi' WHERE status IN ('awaiting','queued','sent')"
        args: list = [iso(datetime.now(UTC))]
        if device_id:
            sql += " AND device_id=?"
            args.append(device_id)
        return self.db.execute(sql, args).rowcount

    def recent_count(self, device_id: str, minutes: int = 60, now: datetime | None = None) -> int:
        since = iso((now or datetime.now(UTC)) - timedelta(minutes=minutes))
        return int(self.db.query(
            "SELECT COUNT(*) n FROM device_commands WHERE device_id=? AND created>=? AND status!='awaiting'",
            (device_id, since))[0]["n"])

    def recent(self, limit: int = 10):
        return self.db.query("SELECT * FROM device_commands ORDER BY id DESC LIMIT ?", (limit,))
