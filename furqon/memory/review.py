"""Takrorlash seansi (Leitner): bot so'zni so'raydi, foydalanuvchi ma'nosini yozadi."""
from __future__ import annotations

import difflib
import json
import re
from datetime import datetime, timedelta, timezone

from .store import MemoryStore
from .textparse import norm, stem

UTC = timezone.utc
SESSION_KEY = "review_state"
IDLE = timedelta(minutes=30)
SIZE = 5
GIVE_UP = {"?", "bilmayman", "bilmadim", "yo'q", "yoq", "idk", "-", "skip"}


def check_answer(answer: str, meaning: str) -> bool:
    """Ma'no bir nechta variantdan iborat bo'lishi mumkin (vergul, nuqtali vergul, slash)."""
    a = norm(answer)
    if not a or a in GIVE_UP:
        return False
    variants = [norm(v) for v in re.split(r"[,;/]| yoki ", meaning) if norm(v)]
    a_tokens = {stem(t) for t in re.findall(r"[\w']+", a) if len(t) >= 3}
    for v in variants:
        if a == v or difflib.SequenceMatcher(None, a, v).ratio() >= 0.8:
            return True
        v_tokens = {stem(t) for t in re.findall(r"[\w']+", v) if len(t) >= 3}
        if a_tokens and v_tokens and a_tokens >= v_tokens:
            return True
        if len(v_tokens) == 1 and v_tokens & a_tokens and len(a_tokens) <= 2:
            return True
    return False


class ReviewSession:
    def __init__(self, store: MemoryStore):
        self.store = store
        self.db = store.db

    def _load(self) -> dict | None:
        raw = self.db.get_setting(SESSION_KEY)
        try:
            st = json.loads(raw) if raw else None
        except ValueError:
            return None
        return st if isinstance(st, dict) and st.get("ids") else None

    def _save(self, st: dict | None) -> None:
        self.db.set_setting(SESSION_KEY, json.dumps(st) if st else "")

    def active(self, now: datetime | None = None) -> bool:
        st = self._load()
        if not st:
            return False
        now = now or datetime.now(UTC)
        if now - datetime.fromtimestamp(st["ts"], UTC) > IDLE:
            self._save(None)
            return False
        return True

    def _question(self, st: dict) -> str:
        r = self.db.query("SELECT * FROM vocab WHERE id=?", (st["ids"][st["i"]],))[0]
        pos = f" ({r['pos']})" if r["pos"] else ""
        return f"[{st['i'] + 1}/{len(st['ids'])}] «{r['word']}»{pos} nima degani?"

    def start(self, now: datetime | None = None, size: int = SIZE) -> str:
        now = now or datetime.now(UTC)
        due = self.store.due_vocab(now, size)
        if not due:
            return "Hozir takrorlanadigan so'z yo'q 🎉 /addword yoki ro'yxat tashlang."
        st = {"ids": [r["id"] for r in due], "i": 0, "ok": 0, "ts": now.timestamp()}
        self._save(st)
        return ("Takrorlash boshlandi. Ma'nosini yozing. /skip: o'tkazish, /stop: tugatish.\n\n" + self._question(st))

    def stop(self) -> str:
        st = self._load()
        self._save(None)
        return "Takrorlash to'xtatildi." if st else "Faol takrorlash yo'q."

    def answer(self, text: str, now: datetime | None = None, skip: bool = False) -> str:
        now = now or datetime.now(UTC)
        st = self._load()
        if not st:
            return ""
        r = self.db.query("SELECT * FROM vocab WHERE id=?", (st["ids"][st["i"]],))
        if r:
            r = r[0]
            ok = False if skip else check_answer(text, r["meaning"])
            if not skip:
                box = self.store.review_result(r["id"], ok, now)
                if ok:
                    st["ok"] += 1
                msg = (f"✅ To'g'ri! ({r['meaning']})" if ok else f"❌ To'g'ri javob: {r['meaning']}")
                if r["example"]:
                    msg += f"\n   {r['example']}"
                msg += f"\n   Quti: {box}/5" + (" · yodlandi 🎓" if box >= 4 else "")
            else:
                msg = f"O'tkazildi: {r['word']} = {r['meaning']}"
        else:
            msg = ""
        st["i"] += 1
        st["ts"] = now.timestamp()
        if st["i"] >= len(st["ids"]):
            self._save(None)
            return msg + f"\n\nTugadi: {st['ok']}/{len(st['ids'])} to'g'ri. Yana: /review"
        self._save(st)
        return msg + "\n\n" + self._question(st)
