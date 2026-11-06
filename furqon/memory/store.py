"""Xotira ombori: lug'at (Leitner takrorlash), faktlar, natijalar, xatolar."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from ..db import Database
from .textparse import clip, has_secret, norm, uniq

UTC = timezone.utc
BOX_DAYS = [0, 1, 3, 7, 14, 30]          # quti -> keyingi takrorlashgacha kunlar
KNOWN_BOX = 4                            # shu qutidan boshlab "yodlangan"
FACT_KINDS = ("profile", "goal", "habit", "preference", "schedule", "health", "study", "note")
MISTAKE_CATS = ("grammar", "vocab", "spelling", "listening", "reading", "writing", "speaking", "other")


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


class MemoryStore:
    def __init__(self, db: Database):
        self.db = db

    # ================= lug'at =================
    def add_vocab(self, word: str, meaning: str = "", *, pos: str = "", example: str = "", plain=None,
                  topic: str = "", kind: str = "", source_id: int | None = None,
                  now: datetime | None = None) -> tuple[int, bool]:
        """(id, yangi_mi). Mavjud bo'lsa, bo'sh maydonlar to'ldiriladi, 'seen' oshadi."""
        now = now or datetime.now(UTC)
        word = clip(word, 60).strip(" .")
        key = norm(word)
        if not key:
            raise ValueError("bo'sh so'z")
        kind = kind or ("phrase" if len(key.split()) > 1 else "word")
        plain_list = [clip(p, 40) for p in (plain or []) if clip(p, 40)][:4]
        rows = self.db.query("SELECT * FROM vocab WHERE norm=?", (key,))
        if rows:
            r = rows[0]
            sets, args = ["seen=seen+1"], []
            for col, val in (("meaning", clip(meaning, 160)), ("pos", clip(pos, 8)), ("example", clip(example, 200)),
                             ("topic", clip(topic, 40))):
                if val and not r[col]:
                    sets.append(f"{col}=?")
                    args.append(val)
            old_plain = json.loads(r["plain"] or "[]")
            merged = uniq(old_plain + plain_list)[:4]
            if merged != old_plain:
                sets.append("plain=?")
                args.append(json.dumps(merged, ensure_ascii=False))
            self.db.execute(f"UPDATE vocab SET {', '.join(sets)} WHERE id=?", (*args, r["id"]))
            return int(r["id"]), False
        cur = self.db.execute(
            "INSERT INTO vocab(word,norm,kind,pos,meaning,example,plain,topic,added_ts,next_review,source_id,enriched) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (word, key, kind, clip(pos, 8), clip(meaning, 160), clip(example, 200),
             json.dumps(plain_list, ensure_ascii=False), clip(topic, 40), iso(now), iso(now), source_id,
             1 if (plain_list and example) else 0))
        return int(cur.lastrowid), True

    def find_vocab(self, word: str):
        rows = self.db.query("SELECT * FROM vocab WHERE norm=?", (norm(word),))
        return rows[0] if rows else None

    def delete_vocab(self, word: str) -> bool:
        return self.db.execute("DELETE FROM vocab WHERE norm=?", (norm(word),)).rowcount > 0

    def mark_known(self, word: str, now: datetime | None = None) -> bool:
        now = now or datetime.now(UTC)
        r = self.find_vocab(word)
        if not r:
            return False
        self.db.execute("UPDATE vocab SET status='known', box=?, last_review=?, next_review=? WHERE id=?",
                        (KNOWN_BOX, iso(now), iso(now + timedelta(days=BOX_DAYS[KNOWN_BOX])), r["id"]))
        return True

    def list_vocab(self, status: str | None = None, limit: int = 30, topic: str | None = None):
        sql, args = "SELECT * FROM vocab WHERE 1=1", []
        if status in ("learning", "known"):
            sql += " AND status=?"
            args.append(status)
        if topic:
            sql += " AND lower(topic)=?"
            args.append(topic.lower())
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        return self.db.query(sql, args)

    def vocab_counts(self) -> dict[str, int]:
        out = {"learning": 0, "known": 0}
        for r in self.db.query("SELECT status, COUNT(*) n FROM vocab GROUP BY status"):
            out[r["status"]] = r["n"]
        out["total"] = out["learning"] + out["known"]
        return out

    def due_vocab(self, now: datetime | None = None, limit: int = 5):
        now = now or datetime.now(UTC)
        return self.db.query(
            "SELECT * FROM vocab WHERE meaning<>'' AND (next_review IS NULL OR next_review<=?) "
            "ORDER BY box ASC, next_review ASC LIMIT ?", (iso(now), limit))

    def review_result(self, vocab_id: int, correct: bool, now: datetime | None = None) -> int:
        """Leitner: to'g'ri bo'lsa quti +1, xato bo'lsa 0-quti. Yangi qutini qaytaradi."""
        now = now or datetime.now(UTC)
        r = self.db.query("SELECT box FROM vocab WHERE id=?", (vocab_id,))
        if not r:
            return 0
        box = min(r[0]["box"] + 1, len(BOX_DAYS) - 1) if correct else 0
        nxt = now + (timedelta(days=BOX_DAYS[box]) if correct else timedelta(minutes=10))
        status = "known" if box >= KNOWN_BOX else "learning"
        self.db.execute(
            "UPDATE vocab SET box=?, status=?, last_review=?, next_review=?, "
            "correct=correct+?, wrong=wrong+? WHERE id=?",
            (box, status, iso(now), iso(nxt), 1 if correct else 0, 0 if correct else 1, vocab_id))
        return box

    def note_used(self, vocab_id: int, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        self.db.execute("UPDATE vocab SET used=used+1, last_used=? WHERE id=?", (iso(now), vocab_id))
        r = self.db.query("SELECT used, status FROM vocab WHERE id=?", (vocab_id,))[0]
        if r["used"] >= 3 and r["status"] == "learning":
            self.db.execute("UPDATE vocab SET status='known', box=MAX(box,?) WHERE id=?", (KNOWN_BOX, vocab_id))

    def note_suggested(self, vocab_id: int, now: datetime | None = None) -> None:
        self.db.execute("UPDATE vocab SET last_suggest=? WHERE id=?", (iso(now or datetime.now(UTC)), vocab_id))

    def unenriched(self, limit: int = 12):
        return self.db.query("SELECT * FROM vocab WHERE enriched=0 ORDER BY id LIMIT ?", (limit,))

    def enrich(self, vocab_id: int, *, pos: str = "", meaning: str = "", example: str = "", plain=None) -> None:
        r = self.db.query("SELECT * FROM vocab WHERE id=?", (vocab_id,))
        if not r:
            return
        r = r[0]
        sets, args = ["enriched=1"], []
        for col, val, n in (("pos", pos, 8), ("meaning", meaning, 160), ("example", example, 200)):
            if clip(val, n) and not r[col]:
                sets.append(f"{col}=?")
                args.append(clip(val, n))
        pl = [clip(p, 40) for p in (plain or []) if clip(p, 40) and norm(p) != r["norm"]][:4]
        if pl and r["plain"] in ("[]", ""):
            sets.append("plain=?")
            args.append(json.dumps(uniq(pl), ensure_ascii=False))
        self.db.execute(f"UPDATE vocab SET {', '.join(sets)} WHERE id=?", (*args, vocab_id))

    # ================= faktlar =================
    def add_fact(self, text: str, kind: str = "note", importance: int = 3, source_id: int | None = None,
                 manual: bool = False, now: datetime | None = None) -> int | None:
        """Yangi bo'lsa id, takror yoki maxfiy ko'rinishdagi matn bo'lsa None."""
        text = clip(text, 300)
        if len(text) < 4 or has_secret(text):
            return None
        kind = kind if kind in FACT_KINDS else "note"
        importance = max(1, min(5, int(importance) if str(importance).isdigit() else 3))
        try:
            cur = self.db.execute(
                "INSERT INTO facts(ts,kind,text,norm,importance,source_id,manual) VALUES(?,?,?,?,?,?,?)",
                (iso(now or datetime.now(UTC)), kind, text, norm(text), importance, source_id, 1 if manual else 0))
            return int(cur.lastrowid)
        except Exception as e:  # noqa: BLE001
            if "UNIQUE" in str(e):
                return None
            raise

    def list_facts(self, limit: int = 30):
        return self.db.query("SELECT * FROM facts ORDER BY importance DESC, id DESC LIMIT ?", (limit,))

    def delete_fact(self, fid: int) -> bool:
        return self.db.execute("DELETE FROM facts WHERE id=?", (fid,)).rowcount > 0

    # ================= natijalar =================
    def add_result(self, *, exam: str = "", section: str = "", score=None, max_score=None, band=None,
                   taken_on: str = "", note: str = "", source_id: int | None = None,
                   now: datetime | None = None) -> int | None:
        def num(x):
            try:
                v = float(x)
                return v if 0 <= v <= 10000 else None
            except (TypeError, ValueError):
                return None
        score, max_score, band = num(score), num(max_score), num(band)
        if band is not None and band > 9:
            band = None
        if score is None and band is None:
            return None
        try:
            cur = self.db.execute(
                "INSERT INTO results(ts,exam,section,score,max_score,band,taken_on,note,source_id) VALUES(?,?,?,?,?,?,?,?,?)",
                (iso(now or datetime.now(UTC)), clip(exam, 30), clip(section, 30), score, max_score, band,
                 clip(taken_on, 20), clip(note, 200), source_id))
            return int(cur.lastrowid)
        except Exception as e:  # noqa: BLE001
            if "UNIQUE" in str(e):
                return None
            raise

    def list_results(self, limit: int = 10):
        return self.db.query("SELECT * FROM results ORDER BY id DESC LIMIT ?", (limit,))

    # ================= xatolar =================
    def add_mistake(self, *, wrong: str = "", right: str = "", category: str = "other", note: str = "",
                    source_id: int | None = None, now: datetime | None = None) -> tuple[int, bool] | None:
        wrong, right, note = clip(wrong, 160), clip(right, 160), clip(note, 200)
        if not (wrong or note):
            return None
        category = category if category in MISTAKE_CATS else "other"
        key = norm(f"{category}|{wrong}|{right}") if (wrong or right) else norm(f"{category}|{note}")
        ts = iso(now or datetime.now(UTC))
        r = self.db.query("SELECT id FROM mistakes WHERE norm=?", (key,))
        if r:
            self.db.execute("UPDATE mistakes SET times=times+1, last_ts=? WHERE id=?", (ts, r[0]["id"]))
            return int(r[0]["id"]), False
        cur = self.db.execute(
            "INSERT INTO mistakes(ts,last_ts,category,wrong,right,note,norm,source_id) VALUES(?,?,?,?,?,?,?,?)",
            (ts, ts, category, wrong, right, note, key, source_id))
        return int(cur.lastrowid), True

    def list_mistakes(self, limit: int = 15):
        return self.db.query("SELECT * FROM mistakes ORDER BY times DESC, last_ts DESC LIMIT ?", (limit,))

    # ================= umumiy =================
    def counts(self) -> dict[str, int]:
        c = self.vocab_counts()
        c["facts"] = self.db.query("SELECT COUNT(*) n FROM facts")[0]["n"]
        c["results"] = self.db.query("SELECT COUNT(*) n FROM results")[0]["n"]
        c["mistakes"] = self.db.query("SELECT COUNT(*) n FROM mistakes")[0]["n"]
        return c
