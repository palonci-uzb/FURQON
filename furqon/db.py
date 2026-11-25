"""SQLite ma'lumotlar bazasi: versiyali migratsiyalar, inbox, jurnal, sozlamalar."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

# Har bir migratsiya faqat bir marta bajariladi. Keyingi bosqichlar shu ro'yxatga
# YANGI element qo'shadi, eskisini hech qachon o'zgartirmaydi.
MIGRATIONS: list[str] = [
    # 1: asosiy jadvallar
    """
    CREATE TABLE settings (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE events (
        id     INTEGER PRIMARY KEY AUTOINCREMENT,
        ts     TEXT NOT NULL,
        kind   TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_events_kind_ts ON events(kind, ts);
    """,
    # 2: inbox, egasidan kelgan hamma narsa xom holda shu yerga tushadi
    """
    CREATE TABLE inbox (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        ts         TEXT NOT NULL,
        chat_id    INTEGER NOT NULL,
        message_id INTEGER,
        kind       TEXT NOT NULL,          -- text | photo | document | voice | audio | video | other
        text       TEXT NOT NULL DEFAULT '',
        file_id    TEXT,
        file_name  TEXT,
        mime       TEXT,
        size       INTEGER,
        meta       TEXT NOT NULL DEFAULT '{}',
        status     TEXT NOT NULL DEFAULT 'new',   -- new | processed | error
        UNIQUE(chat_id, message_id)
    );
    CREATE INDEX idx_inbox_status ON inbox(status, id);
    """,
    # 3: AI chaqiruvlari statistikasi va suhbat xotirasi
    """
    CREATE TABLE ai_calls (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        ts          TEXT NOT NULL,
        provider    TEXT NOT NULL,
        model       TEXT NOT NULL,
        tier        TEXT NOT NULL,
        ok          INTEGER NOT NULL,
        status_code INTEGER,
        latency_ms  INTEGER,
        tokens_in   INTEGER,
        tokens_out  INTEGER,
        error       TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_ai_calls_ts ON ai_calls(ts);
    CREATE TABLE conversation (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        ts      TEXT NOT NULL,
        chat_id INTEGER NOT NULL,
        role    TEXT NOT NULL,
        content TEXT NOT NULL
    );
    CREATE INDEX idx_conv_chat ON conversation(chat_id, id);
    """,
    # 4: Notification Center: qurilmalar, bildirishnomalar, yetkazish jurnali, budilniklar
    """
    CREATE TABLE devices (
        id           TEXT PRIMARY KEY,
        name         TEXT NOT NULL,
        platform     TEXT NOT NULL DEFAULT 'android',
        token_hash   TEXT NOT NULL UNIQUE,
        fcm_token    TEXT,
        caps         TEXT NOT NULL DEFAULT '{}',
        created_at   TEXT NOT NULL,
        last_seen    TEXT,
        last_push_ok TEXT,
        last_error   TEXT NOT NULL DEFAULT '',
        enabled      INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE pair_codes (
        code    TEXT PRIMARY KEY,
        expires TEXT NOT NULL,
        used    INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE notifications (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at      TEXT NOT NULL,
        kind            TEXT NOT NULL DEFAULT 'reminder',
        title           TEXT NOT NULL,
        body            TEXT NOT NULL DEFAULT '',
        priority        TEXT NOT NULL DEFAULT 'normal',
        source          TEXT NOT NULL DEFAULT 'user',
        due_at          TEXT NOT NULL,
        repeat          TEXT NOT NULL DEFAULT '',
        target          TEXT NOT NULL DEFAULT 'all',
        status          TEXT NOT NULL DEFAULT 'scheduled',
        dedupe_key      TEXT UNIQUE,
        attempts        INTEGER NOT NULL DEFAULT 0,
        next_attempt_at TEXT,
        sent_at         TEXT,
        acked_at        TEXT,
        nag_count       INTEGER NOT NULL DEFAULT 0,
        last_nag_at     TEXT,
        tg_sent         INTEGER NOT NULL DEFAULT 0,
        last_error      TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_notif_due ON notifications(status, due_at);
    CREATE TABLE deliveries (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        notification_id INTEGER NOT NULL,
        device_id       TEXT,
        channel         TEXT NOT NULL,
        status          TEXT NOT NULL,
        ts              TEXT NOT NULL,
        error           TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_deliv_notif ON deliveries(notification_id);
    CREATE INDEX idx_deliv_dev ON deliveries(device_id, notification_id);
    CREATE TABLE alarms (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        label       TEXT NOT NULL DEFAULT '',
        hh          INTEGER NOT NULL,
        mm          INTEGER NOT NULL,
        repeat      TEXT NOT NULL DEFAULT '',
        enabled     INTEGER NOT NULL DEFAULT 1,
        snooze_min  INTEGER NOT NULL DEFAULT 5,
        next_fire   TEXT,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL
    );
    """,
    # 5: Memory: lug'at, faktlar, natijalar, xatolar
    """
    CREATE TABLE vocab (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        word        TEXT NOT NULL,
        norm        TEXT NOT NULL UNIQUE,
        kind        TEXT NOT NULL DEFAULT 'word',
        pos         TEXT NOT NULL DEFAULT '',
        meaning     TEXT NOT NULL DEFAULT '',
        example     TEXT NOT NULL DEFAULT '',
        plain       TEXT NOT NULL DEFAULT '[]',
        topic       TEXT NOT NULL DEFAULT '',
        status      TEXT NOT NULL DEFAULT 'learning',
        box         INTEGER NOT NULL DEFAULT 0,
        added_ts    TEXT NOT NULL,
        last_review TEXT,
        next_review TEXT,
        seen        INTEGER NOT NULL DEFAULT 1,
        correct     INTEGER NOT NULL DEFAULT 0,
        wrong       INTEGER NOT NULL DEFAULT 0,
        used        INTEGER NOT NULL DEFAULT 0,
        last_used   TEXT,
        last_suggest TEXT,
        enriched    INTEGER NOT NULL DEFAULT 0,
        source_id   INTEGER
    );
    CREATE INDEX idx_vocab_status ON vocab(status, next_review);
    CREATE TABLE facts (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        ts         TEXT NOT NULL,
        kind       TEXT NOT NULL DEFAULT 'note',
        text       TEXT NOT NULL,
        norm       TEXT NOT NULL UNIQUE,
        importance INTEGER NOT NULL DEFAULT 3,
        source_id  INTEGER,
        manual     INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE results (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        ts         TEXT NOT NULL,
        exam       TEXT NOT NULL DEFAULT '',
        section    TEXT NOT NULL DEFAULT '',
        score      REAL,
        max_score  REAL,
        band       REAL,
        taken_on   TEXT NOT NULL DEFAULT '',
        note       TEXT NOT NULL DEFAULT '',
        source_id  INTEGER,
        UNIQUE(exam, section, score, max_score, band, taken_on, source_id)
    );
    CREATE TABLE mistakes (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        ts        TEXT NOT NULL,
        last_ts   TEXT NOT NULL,
        category  TEXT NOT NULL DEFAULT 'other',
        wrong     TEXT NOT NULL DEFAULT '',
        right     TEXT NOT NULL DEFAULT '',
        note      TEXT NOT NULL DEFAULT '',
        times     INTEGER NOT NULL DEFAULT 1,
        norm      TEXT NOT NULL UNIQUE,
        source_id INTEGER
    );
    """,
    # 6: Life Tracker: kundalik yozuvlar, odatlar, maqsadlar
    """
    CREATE TABLE entries (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        ts        TEXT NOT NULL,
        day       TEXT NOT NULL,
        kind      TEXT NOT NULL,
        value     REAL,
        note      TEXT NOT NULL DEFAULT '',
        source    TEXT NOT NULL DEFAULT 'manual',
        source_id INTEGER
    );
    CREATE INDEX idx_entries_day ON entries(day, kind);
    CREATE TABLE habits (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        name            TEXT NOT NULL,
        norm            TEXT NOT NULL UNIQUE,
        per_week        INTEGER NOT NULL DEFAULT 7,
        active          INTEGER NOT NULL DEFAULT 1,
        created_day     TEXT NOT NULL
    );
    CREATE TABLE habit_logs (
        habit_id INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
        day      TEXT NOT NULL,
        ts       TEXT NOT NULL,
        PRIMARY KEY (habit_id, day)
    );
    CREATE TABLE goals (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        title      TEXT NOT NULL,
        kind       TEXT NOT NULL DEFAULT 'other',
        target     REAL,
        current    REAL,
        unit       TEXT NOT NULL DEFAULT '',
        deadline   TEXT NOT NULL DEFAULT '',
        status     TEXT NOT NULL DEFAULT 'active',
        created_ts TEXT NOT NULL
    );
    """,
    # 7: Connectors: tashqi loyihalarga ishonchli yuborish navbati (outbox)
    """
    CREATE TABLE outbox (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        project   TEXT NOT NULL,
        action    TEXT NOT NULL,
        payload   TEXT NOT NULL,
        idem      TEXT NOT NULL,
        status    TEXT NOT NULL DEFAULT 'pending',
        attempts  INTEGER NOT NULL DEFAULT 0,
        created   TEXT NOT NULL,
        next_try  TEXT NOT NULL,
        last_error TEXT NOT NULL DEFAULT '',
        done_ts   TEXT,
        UNIQUE(project, idem)
    );
    CREATE INDEX idx_outbox_due ON outbox(status, next_try);
    """,
    # 8: Device control: qurilma ruxsatlari va buyruqlar jurnali
    """
    CREATE TABLE device_control (
        device_id  TEXT PRIMARY KEY,
        allowed    INTEGER NOT NULL DEFAULT 0,
        screenshot INTEGER NOT NULL DEFAULT 0,
        alias      TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE device_commands (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        device_id TEXT NOT NULL,
        action    TEXT NOT NULL,
        params    TEXT NOT NULL DEFAULT '{}',
        source    TEXT NOT NULL,
        status    TEXT NOT NULL,
        created   TEXT NOT NULL,
        expires   TEXT NOT NULL,
        sent_ts   TEXT,
        done_ts   TEXT,
        result    TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_cmd_dev ON device_commands(device_id, status);
    """,
    # 9: Mind: xarakter, saboqlar, neyron tarmog'i, skill'lar
    """
    CREATE TABLE traits (
        key      TEXT PRIMARY KEY,
        value    REAL NOT NULL,
        evidence REAL NOT NULL DEFAULT 0,
        locked   INTEGER NOT NULL DEFAULT 0,
        updated  TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE ai_replies (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id   INTEGER NOT NULL,
        user_text TEXT NOT NULL,
        reply     TEXT NOT NULL,
        traits    TEXT NOT NULL DEFAULT '{}',
        rating    INTEGER NOT NULL DEFAULT 0,
        reason    TEXT NOT NULL DEFAULT '',
        created   TEXT NOT NULL
    );
    CREATE TABLE lessons (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        rule      TEXT NOT NULL,
        raw       TEXT NOT NULL DEFAULT '',
        source    TEXT NOT NULL,
        distilled INTEGER NOT NULL DEFAULT 0,
        hits      INTEGER NOT NULL DEFAULT 1,
        active    INTEGER NOT NULL DEFAULT 1,
        created   TEXT NOT NULL,
        ref       INTEGER
    );
    CREATE TABLE neurons (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        label     TEXT NOT NULL UNIQUE,
        kind      TEXT NOT NULL DEFAULT 'concept',
        weight    REAL NOT NULL DEFAULT 1,
        fires     INTEGER NOT NULL DEFAULT 0,
        last_text TEXT NOT NULL DEFAULT '',
        created   TEXT NOT NULL,
        last_fire TEXT NOT NULL
    );
    CREATE TABLE seeds (
        label     TEXT PRIMARY KEY,
        n         INTEGER NOT NULL DEFAULT 1,
        last_text TEXT NOT NULL DEFAULT '',
        last_seen TEXT NOT NULL
    );
    CREATE TABLE synapses (
        a         INTEGER NOT NULL,
        b         INTEGER NOT NULL,
        weight    REAL NOT NULL DEFAULT 0,
        fires     INTEGER NOT NULL DEFAULT 0,
        last_fire TEXT NOT NULL,
        PRIMARY KEY (a, b)
    );
    CREATE TABLE skills (
        name    TEXT PRIMARY KEY,
        steps   TEXT NOT NULL,
        created TEXT NOT NULL,
        uses    INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE cmd_log (
        id  INTEGER PRIMARY KEY AUTOINCREMENT,
        ts  TEXT NOT NULL,
        cmd TEXT NOT NULL
    );
    CREATE TABLE skill_hints (
        sig   TEXT PRIMARY KEY,
        shown INTEGER NOT NULL DEFAULT 0
    );
    """,
    # 10: Kun rejasi: qoralama va kunlik bloklar
    """
    CREATE TABLE plan_draft (
        id      INTEGER PRIMARY KEY CHECK (id = 1),
        data    TEXT NOT NULL,
        state   TEXT NOT NULL DEFAULT 'collecting',
        created TEXT NOT NULL
    );
    CREATE TABLE plan_items (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        day          TEXT NOT NULL,
        name         TEXT NOT NULL,
        start_min    INTEGER NOT NULL,
        dur_min      INTEGER NOT NULL,
        fixed        INTEGER NOT NULL DEFAULT 0,
        status       TEXT NOT NULL DEFAULT 'planned',
        actual_start INTEGER,
        actual_end   INTEGER,
        remote_id    INTEGER
    );
    CREATE INDEX idx_plan_items_day ON plan_items(day, start_min);
    """,
    # 11: Kuzatiladigan ilovalar ro'yxati va foydalanish statistikasi
    """
    CREATE TABLE watch_apps (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        label   TEXT NOT NULL UNIQUE COLLATE NOCASE,
        package TEXT NOT NULL DEFAULT '',
        url     TEXT NOT NULL DEFAULT '',
        watch   INTEGER NOT NULL DEFAULT 1,
        launch  INTEGER NOT NULL DEFAULT 1,
        created TEXT NOT NULL
    );
    CREATE TABLE app_usage (
        day       TEXT NOT NULL,
        device_id TEXT NOT NULL,
        package   TEXT NOT NULL,
        seconds   INTEGER NOT NULL DEFAULT 0,
        opens     INTEGER NOT NULL DEFAULT 0,
        last_used TEXT,
        PRIMARY KEY (day, device_id, package)
    );
    """,
    # 12: Mavzu/davr neyronlariga bog'langan faktlar (masalan «2019 · maktab» ga tegishli gaplar)
    """
    CREATE TABLE neuron_facts (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        neuron_id INTEGER NOT NULL,
        text      TEXT NOT NULL,
        created   TEXT NOT NULL
    );
    CREATE INDEX idx_neuron_facts ON neuron_facts(neuron_id)
    """,
]


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self.migrate()

    # ---- migratsiya ----
    def schema_version(self) -> int:
        return int(self._conn.execute("PRAGMA user_version").fetchone()[0])

    def migrate(self) -> int:
        with self._lock:
            current = self.schema_version()
            for i, sql in enumerate(MIGRATIONS, start=1):
                if i <= current:
                    continue
                try:
                    self._conn.execute("BEGIN")
                    for stmt in filter(None, (s.strip() for s in sql.split(";"))):
                        self._conn.execute(stmt)
                    self._conn.execute(f"PRAGMA user_version={i}")
                    self._conn.execute("COMMIT")
                except Exception:
                    self._conn.execute("ROLLBACK")
                    raise
            return self.schema_version()

    # ---- umumiy ----
    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, tuple(params))

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchall()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def is_fresh(self) -> bool:
        """Hali hech narsa saqlanmagan (yangi, bo'sh baza): ega ham, hodisa ham yo'q."""
        return not self.query("SELECT 1 FROM settings WHERE key='owner_id' LIMIT 1") and \
            not self.query("SELECT 1 FROM events WHERE kind!='backup' LIMIT 1")

    def restore_from(self, src: Path | str) -> None:
        """Tekshirilgan zaxira faylini joriy bazaning ustiga qo'yadi (ochiq ulanishni uzmasdan)."""
        s = sqlite3.connect(str(src))
        try:
            with self._lock:
                s.backup(self._conn)
        finally:
            s.close()
        self.migrate()

    def ping(self) -> bool:
        try:
            return self.query("SELECT 1")[0][0] == 1
        except Exception:
            return False

    # ---- sozlamalar ----
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        rows = self.query("SELECT value FROM settings WHERE key=?", (key,))
        return rows[0]["value"] if rows else default

    def set_setting(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    # ---- jurnal ----
    def log_event(self, kind: str, detail: str = "") -> None:
        self.execute("INSERT INTO events(ts,kind,detail) VALUES(?,?,?)", (utcnow(), kind, detail[:2000]))

    def recent_events(self, limit: int = 10, kind: str | None = None) -> list[sqlite3.Row]:
        if kind:
            return self.query("SELECT * FROM events WHERE kind=? ORDER BY id DESC LIMIT ?", (kind, limit))
        return self.query("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))

    # ---- inbox ----
    def add_inbox(
        self,
        chat_id: int,
        message_id: int | None,
        kind: str,
        text: str = "",
        file_id: str | None = None,
        file_name: str | None = None,
        mime: str | None = None,
        size: int | None = None,
        meta: dict | None = None,
    ) -> int | None:
        """Yangi element qo'shadi. Takroriy (xuddi shu xabar) bo'lsa None qaytaradi."""
        try:
            cur = self.execute(
                "INSERT INTO inbox(ts,chat_id,message_id,kind,text,file_id,file_name,mime,size,meta) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (utcnow(), chat_id, message_id, kind, text, file_id, file_name, mime, size,
                 json.dumps(meta or {}, ensure_ascii=False)),
            )
            return int(cur.lastrowid)
        except sqlite3.IntegrityError:
            return None

    def inbox_counts(self) -> dict[str, int]:
        rows = self.query("SELECT status, COUNT(*) AS n FROM inbox GROUP BY status")
        out = {"new": 0, "processed": 0, "error": 0}
        out.update({r["status"]: r["n"] for r in rows})
        return out

    def inbox_recent(self, limit: int = 5) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM inbox ORDER BY id DESC LIMIT ?", (limit,))

    def inbox_pending(self, limit: int = 50) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM inbox WHERE status='new' ORDER BY id LIMIT ?", (limit,))

    def inbox_mark(self, item_id: int, status: str) -> None:
        self.execute("UPDATE inbox SET status=? WHERE id=?", (status, item_id))

    def inbox_set_meta(self, item_id: int, extra: dict) -> None:
        rows = self.query("SELECT meta FROM inbox WHERE id=?", (item_id,))
        if not rows:
            return
        meta = json.loads(rows[0]["meta"] or "{}")
        meta.update(extra)
        self.execute("UPDATE inbox SET meta=? WHERE id=?", (json.dumps(meta, ensure_ascii=False), item_id))

    # ---- AI statistikasi ----
    def add_ai_call(self, provider: str, model: str, tier: str, ok: bool, status_code: int | None,
                    latency_ms: int | None, tokens_in: int | None, tokens_out: int | None, error: str = "") -> None:
        self.execute(
            "INSERT INTO ai_calls(ts,provider,model,tier,ok,status_code,latency_ms,tokens_in,tokens_out,error) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (utcnow(), provider, model, tier, 1 if ok else 0, status_code, latency_ms, tokens_in, tokens_out,
             error[:300]),
        )

    def ai_stats(self, hours: int = 24) -> list[sqlite3.Row]:
        since = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return self.query(
            "SELECT provider, SUM(ok) AS ok, COUNT(*)-SUM(ok) AS fail, "
            "CAST(AVG(CASE WHEN ok=1 THEN latency_ms END) AS INTEGER) AS avg_ms, "
            "COALESCE(SUM(tokens_in),0) AS tin, COALESCE(SUM(tokens_out),0) AS tout "
            "FROM ai_calls WHERE ts>=? GROUP BY provider ORDER BY ok DESC",
            (since,),
        )

    # ---- suhbat xotirasi ----
    def conv_add(self, chat_id: int, role: str, content: str) -> None:
        self.execute("INSERT INTO conversation(ts,chat_id,role,content) VALUES(?,?,?,?)",
                     (utcnow(), chat_id, role, content[:6000]))

    def conv_recent(self, chat_id: int, limit: int = 12) -> list[dict]:
        rows = self.query("SELECT role, content FROM conversation WHERE chat_id=? ORDER BY id DESC LIMIT ?",
                          (chat_id, limit))
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def conv_clear(self, chat_id: int) -> int:
        return self.execute("DELETE FROM conversation WHERE chat_id=?", (chat_id,)).rowcount

    def conv_trim(self, chat_id: int, keep: int = 200) -> None:
        self.execute(
            "DELETE FROM conversation WHERE chat_id=? AND id NOT IN "
            "(SELECT id FROM conversation WHERE chat_id=? ORDER BY id DESC LIMIT ?)",
            (chat_id, chat_id, keep),
        )

    # ---- zaxira ----
    def backup_to(self, dest: Path | str) -> Path:
        """SQLite'ning xavfsiz backup API'si bilan nusxa oladi (yozish davomida ham to'g'ri)."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            target = sqlite3.connect(str(dest))
            try:
                self._conn.backup(target)
            finally:
                target.close()
        return dest
