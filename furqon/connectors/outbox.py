"""Outbox: tashqi loyiha uxlab yotgan yoki o'chiq bo'lsa ham hech narsa yo'qolmaydi.
(project, idem) UNIQUE: bir xil amal ikki marta navbatga tushmaydi, loyiha tomonida ham idem-kalit bilan takror yozilmaydi."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
BACKOFF = [30, 120, 600, 1800, 7200, 21600]  # soniya
MAX_ATTEMPTS = 8


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="seconds")


class Outbox:
    def __init__(self, db):
        self.db = db

    def add(self, project: str, action: str, payload: dict, idem: str, now: datetime | None = None) -> bool:
        """True - yangi qo'shildi, False - allaqachon bor edi."""
        now = now or datetime.now(UTC)
        cur = self.db.execute(
            "INSERT OR IGNORE INTO outbox(project,action,payload,idem,created,next_try) VALUES(?,?,?,?,?,?)",
            (project, action, json.dumps(payload, ensure_ascii=False), idem[:120], _iso(now), _iso(now)))
        return cur.rowcount > 0

    def due(self, project: str | None = None, limit: int = 20, now: datetime | None = None):
        now = now or datetime.now(UTC)
        sql = "SELECT * FROM outbox WHERE status='pending' AND next_try<=?"
        args: list = [_iso(now)]
        if project:
            sql += " AND project=?"
            args.append(project)
        return self.db.query(sql + " ORDER BY id LIMIT ?", (*args, limit))

    def mark_sent(self, oid: int, now: datetime | None = None) -> None:
        self.db.execute("UPDATE outbox SET status='sent', done_ts=?, last_error='' WHERE id=?",
                        (_iso(now or datetime.now(UTC)), oid))

    def mark_failed(self, oid: int, error: str, retryable: bool, now: datetime | None = None) -> str:
        now = now or datetime.now(UTC)
        row = self.db.query("SELECT attempts FROM outbox WHERE id=?", (oid,))[0]
        n = int(row["attempts"]) + 1
        if not retryable or n >= MAX_ATTEMPTS:
            self.db.execute("UPDATE outbox SET status='dead', attempts=?, last_error=?, done_ts=? WHERE id=?",
                            (n, error[:200], _iso(now), oid))
            return "dead"
        wait = BACKOFF[min(n - 1, len(BACKOFF) - 1)]
        self.db.execute("UPDATE outbox SET attempts=?, last_error=?, next_try=? WHERE id=?",
                        (n, error[:200], _iso(now + timedelta(seconds=wait)), oid))
        return "retry"

    def retry_dead(self, project: str | None = None) -> int:
        sql, args = "UPDATE outbox SET status='pending', attempts=0, next_try=? WHERE status='dead'", [_iso(datetime.now(UTC))]
        if project:
            sql += " AND project=?"
            args.append(project)
        return self.db.execute(sql, args).rowcount

    def counts(self, project: str | None = None) -> dict[str, int]:
        sql = "SELECT status, COUNT(*) n FROM outbox"
        args: tuple = ()
        if project:
            sql += " WHERE project=?"
            args = (project,)
        out = {"pending": 0, "sent": 0, "dead": 0}
        for r in self.db.query(sql + " GROUP BY status", args):
            out[r["status"]] = int(r["n"])
        return out

    def purge(self, days: int = 30) -> int:
        cut = _iso(datetime.now(UTC) - timedelta(days=days))
        return self.db.execute("DELETE FROM outbox WHERE status!='pending' AND COALESCE(done_ts,created)<?", (cut,)).rowcount
