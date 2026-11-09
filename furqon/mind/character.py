"""Xarakter: foydalanuvchidan o'rganiladigan sozlamalar + javoblarga baho (👍/👎) + saboqlar (xatolardan)."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from ..memory.textparse import has_secret
from . import traits as T

UTC = timezone.utc
CORRECTION = re.compile(r"^\s*(?:yo'q|yoq|noto'g'ri|notogri|xato|adashding|adashyapsan|bunday\s+emas|bu\s+noto'g'ri|aslida)\b", re.I)
MAX_LESSONS = 40


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Character:
    def __init__(self, db):
        self.db = db
        self._seed()

    def _seed(self) -> None:
        for k in T.TRAITS:
            self.db.execute("INSERT OR IGNORE INTO traits(key,value,evidence,locked,updated) VALUES(?,?,?,?,?)",
                            (k, T.NEUTRAL, 0.0, 0, ""))

    # ---------- sozlamalar ----------
    def all(self) -> dict[str, dict]:
        return {r["key"]: {"value": float(r["value"]), "evidence": float(r["evidence"]), "locked": bool(r["locked"])}
                for r in self.db.query("SELECT * FROM traits")}

    def auto_on(self) -> bool:
        return (self.db.get_setting("character_auto", "on") or "on") == "on"

    def set_auto(self, on: bool) -> None:
        self.db.set_setting("character_auto", "on" if on else "off")

    def nudge(self, key: str, delta: float, strength: float) -> bool:
        """Qulflanmagan o'lchamni siljitadi. True: o'zgardi."""
        if key not in T.TRAITS or not self.auto_on():
            return False
        row = self.db.query("SELECT * FROM traits WHERE key=?", (key,))[0]
        if row["locked"]:
            return False
        v = T.clamp(float(row["value"]) + delta)
        self.db.execute("UPDATE traits SET value=?, evidence=evidence+?, updated=? WHERE key=?", (v, strength, _now(), key))
        return True

    def set_value(self, key: str, value: float) -> bool:
        if key not in T.TRAITS:
            return False
        self.db.execute("UPDATE traits SET value=?, evidence=?, locked=1, updated=? WHERE key=?",
                        (T.clamp(value), T.STRONG, _now(), key))
        return True

    def unlock(self, key: str) -> bool:
        return self.db.execute("UPDATE traits SET locked=0 WHERE key=?", (key,)).rowcount == 1

    def reset(self) -> None:
        self.db.execute("UPDATE traits SET value=?, evidence=0, locked=0, updated=''", (T.NEUTRAL,))

    # ---------- signallar ----------
    def observe(self, text: str) -> list[str]:
        """Foydalanuvchi xabaridan o'rganadi. Qaytaradi: kuchli (aniq) o'zgarishlar tavsifi."""
        changed = []
        for key, delta in T.parse_explicit(text):
            if self.nudge(key, delta, T.STRONG):
                changed.append(f"{key} {'↑' if delta > 0 else '↓'}")
        if not changed:
            for key, delta in T.weak_signals(text):
                self.nudge(key, delta, T.WEAK)
        return changed

    # ---------- javoblar va baholar ----------
    def add_reply(self, chat_id: int, user_text: str, reply: str) -> int:
        snap = {k: round(v["value"], 2) for k, v in self.all().items()}
        cur = self.db.execute("INSERT INTO ai_replies(chat_id,user_text,reply,traits,created) VALUES(?,?,?,?,?)",
                              (chat_id, user_text[:600], reply[:2000], json.dumps(snap), _now()))
        self.db.execute("DELETE FROM ai_replies WHERE id < (SELECT MAX(id) FROM ai_replies) - 300")
        return int(cur.lastrowid)

    def get_reply(self, rid: int):
        r = self.db.query("SELECT * FROM ai_replies WHERE id=?", (rid,))
        return r[0] if r else None

    def rate(self, rid: int, rating: int, reason: str = "") -> str:
        """+1 yoqdi, -1 yoqmadi (sabab bilan). Qaytaradi: foydalanuvchiga qisqa javob."""
        r = self.get_reply(rid)
        if r is None:
            return "Bu javob endi saqlanmagan."
        self.db.execute("UPDATE ai_replies SET rating=?, reason=? WHERE id=?", (rating, reason[:40], rid))
        if rating > 0:
            for k, v in json.loads(r["traits"]).items():
                if abs(v - T.NEUTRAL) > 0.15:
                    self.db.execute("UPDATE traits SET evidence=evidence+0.3 WHERE key=? AND locked=0", (k,))
            return "Rahmat, shu uslubni davom ettiraman."
        return self._apply_dislike(r, reason)

    def _apply_dislike(self, r, reason: str) -> str:
        if reason == "long":
            self.nudge("brevity", +0.15, T.STRONG)
            return "Tushundim, qisqaroq yozaman."
        if reason == "short":
            self.nudge("brevity", -0.15, T.STRONG)
            self.nudge("detail", +0.15, T.STRONG)
            return "Tushundim, batafsilroq yozaman."
        if reason == "tone":
            self.nudge("directness", -0.1, T.STRONG)
            self.nudge("warmth", +0.1, T.STRONG)
            self.add_lesson("Ohang yoqmadi: yumshoqroq va hurmatliroq gapir.", f"javob #{r['id']}", "feedback", r["id"])
            return "Tushundim, ohangni yumshataman."
        if reason == "wrong":
            self.add_lesson(f"Xato javob berilgan: «{r['user_text'][:80]}» savoliga. Ishonchsiz bo'lsang, shuni ayt.",
                            f"Savol: {r['user_text'][:200]} | Javob: {r['reply'][:300]}", "feedback", r["id"])
            return "Xatoni eslab qoldim va keyingi safar ehtiyot bo'laman."
        return "Fikringiz uchun rahmat."

    # ---------- saboqlar ----------
    def add_lesson(self, rule: str, raw: str, source: str, ref: int | None = None) -> int | None:
        rule = " ".join(rule.split())[:200]
        if not rule or has_secret(rule) or has_secret(raw):
            return None
        same = self.db.query("SELECT id FROM lessons WHERE active=1 AND rule=?", (rule,))
        if same:
            self.db.execute("UPDATE lessons SET hits=hits+1 WHERE id=?", (same[0]["id"],))
            return int(same[0]["id"])
        cur = self.db.execute("INSERT INTO lessons(rule,raw,source,distilled,created,ref) VALUES(?,?,?,?,?,?)",
                              (rule, raw[:600], source, 1 if source != "correction" else 0, _now(), ref))
        self.db.execute("UPDATE lessons SET active=0 WHERE active=1 AND id NOT IN "
                        "(SELECT id FROM lessons WHERE active=1 ORDER BY hits DESC, id DESC LIMIT ?)", (MAX_LESSONS,))
        return int(cur.lastrowid)

    def detect_correction(self, text: str, prev_assistant: str | None) -> bool:
        """Foydalanuvchi oldingi javobni tuzatdimi? Bo'lsa saboq yozadi."""
        if not prev_assistant or not CORRECTION.match(text or "") or len(text) > 300:
            return False
        body = " ".join(text.split())
        self.add_lesson(f"Foydalanuvchi tuzatdi: «{body[:140]}»",
                        f"Tuzatish: {body[:250]} | Oldingi javob: {prev_assistant[:300]}", "correction")
        return True

    def active_lessons(self, limit: int = 6):
        return self.db.query("SELECT * FROM lessons WHERE active=1 ORDER BY distilled DESC, hits DESC, id DESC LIMIT ?", (limit,))

    def all_lessons(self, limit: int = 30):
        return self.db.query("SELECT * FROM lessons WHERE active=1 ORDER BY id DESC LIMIT ?", (limit,))

    def delete_lesson(self, lid: int) -> bool:
        return self.db.execute("UPDATE lessons SET active=0 WHERE id=? AND active=1", (lid,)).rowcount == 1

    def clear_lessons(self) -> int:
        return self.db.execute("UPDATE lessons SET active=0 WHERE active=1").rowcount

    def undistilled(self, limit: int = 5):
        return self.db.query("SELECT * FROM lessons WHERE active=1 AND distilled=0 ORDER BY id LIMIT ?", (limit,))

    def set_rule(self, lid: int, rule: str) -> None:
        rule = " ".join(rule.split())[:200]
        if rule and not has_secret(rule):
            self.db.execute("UPDATE lessons SET rule=?, distilled=1 WHERE id=?", (rule, lid))
        else:
            self.db.execute("UPDATE lessons SET distilled=1 WHERE id=?", (lid,))

    # ---------- prompt ----------
    CORE = ("O'ZGARMAS YADRO: halol va aniq bo'l. Xato qilsang yoki bilmasang, ochiq ayt. Egang xohlasa ham yolg'on maqtov, "
            "bo'lmagan narsani 'bajardim/eslab qoldim' deyish yo'q. Xarakter faqat uslubni o'zgartiradi, haqiqatni emas.")

    def prompt(self) -> str:
        parts = [self.CORE]
        lines = T.style_lines(self.all())
        if lines:
            parts.append("Egangga moslashgan uslub (u bilan o'rganib shakllangan): " + " ".join(lines))
        les = self.active_lessons(6)
        if les:
            parts.append("Oldingi xatolaringdan saboqlar (takrorlama):\n" + "\n".join(f"- {r['rule']}" for r in les))
        return "\n".join(parts)

    def summary(self) -> str:
        t = self.all()
        rows = []
        for k, (lo, hi) in T.TRAITS.items():
            v = t[k]
            lock = " 🔒" if v["locked"] else ""
            rows.append(f"{k:<10} {lo[:14]:>14} {T.bar(v['value'])} {hi[:16]:<16} ({v['evidence']:.1f}){lock}")
        mode = "yoqilgan" if self.auto_on() else "muzlatilgan"
        return (f"Xarakter: {T.describe(t)}\nO'z-o'zidan moslashish: {mode}\n" + "\n".join(rows)
                + "\n\n(raqam = dalil miqdori. Dalil 1.0 dan oshgach uslub javoblarga ta'sir qiladi)")
