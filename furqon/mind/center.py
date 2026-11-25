"""MindCenter: xarakter + neyron grafi + saboqlar + skill'lar + ovozni bir joyga yig'adi.
Halollik yadrosi (Character.CORE) o'zgarmaydi; moslashish faqat uslubga ta'sir qiladi."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from . import traits as T
from .character import Character, has_secret
from .mirror import mirror_line
from .neurons import NeuronGraph
from .skills import Skills
from .voice import LANGS

log = logging.getLogger("furqon.mind")
UTC = timezone.utc
REFUSAL = "Buni qila olmayman: halollik FURQON'ning o'zgarmas qismi. Uslubni (qisqa/uzun, iliq/rasmiy...) o'zgartira olaman."
DISTILL_PROMPT = ("Quyidagi voqeadan AI yordamchi uchun BITTA qisqa qoida (o'zbekcha, 1 gap, 120 belgigacha, "
                  "buyruq shaklida) yoz. Faqat qoidaning o'zini yoz.\n\n{raw}")


class MindCenter:
    def __init__(self, db, tz, memory=None, life=None, transcriber=None, router=None):
        self.db, self.tz, self.memory, self.life = db, tz, memory, life
        self.transcriber, self.router = transcriber, router
        self.character = Character(db)
        self.neurons = NeuronGraph(db)
        try:
            self.neurons.backfill_topics()
        except Exception:  # noqa: BLE001
            log.exception("neuron backfill")
        self.skills = Skills(db)

    # ---- sozlamalar ----
    def feedback_ui(self) -> bool:
        """👍/👎 tugmalari va «xatoni yozdim» xabari: standart o'chiq (shovqin bo'lmasin)."""
        return self.db.get_setting("feedback_ui") == "1"

    def set_feedback_ui(self, on: bool) -> None:
        self.db.set_setting("feedback_ui", "1" if on else "0")

    def voice_lang(self) -> str:
        v = self.db.get_setting("voice_lang") or "auto"
        return v if v in LANGS else "auto"

    def set_voice_lang(self, v: str) -> bool:
        if v not in LANGS:
            return False
        self.db.set_setting("voice_lang", v)
        return True

    def voice_max_s(self) -> int:
        v = self.db.get_setting("voice_max_s")
        return int(v) if v and v.isdigit() else 120

    # ---- o'rganish ----
    def observe_user(self, text: str, prev_assistant: str | None = None) -> dict:
        out = {"refusal": None, "changed": [], "correction": False}
        if not text or text.startswith("/"):
            return out
        if T.SYCOPHANCY.search(text):
            out["refusal"] = REFUSAL
            return out
        try:
            out["changed"] = self.character.observe(text)
            out["correction"] = self.character.detect_correction(text, prev_assistant)
            self.neurons.observe(text)
        except Exception:  # noqa: BLE001
            log.exception("mind.observe")
        return out

    def record_reply(self, chat_id: int, user_text: str, reply: str) -> int:
        return self.character.add_reply(chat_id, user_text, reply)

    def feedback(self, rid: int, rating: int, reason: str = "") -> str:
        return self.character.rate(rid, rating, reason)

    def context(self, user_text: str = "") -> str:
        parts = [self.character.prompt()]
        m = mirror_line(user_text)
        if m:
            parts.append(m)
        n = self.neurons.context(user_text) if user_text else ""
        if n:
            parts.append(n)
        return "\n".join(parts)

    # ---- saboqlarni AI bilan qisqartirish ----
    @staticmethod
    def _clean_rule(s: str) -> str:
        s = " ".join((s or "").replace("\n", " ").split()).strip(" \"'«»-•*")
        return s[:200]

    def reflect(self, router=None) -> int:
        router = router or self.router
        if router is None or router.active_count() == 0:
            return 0
        n = 0
        for les in self.character.undistilled(3):
            raw = les["raw"] or les["rule"]
            if has_secret(raw):
                self.character.set_rule(les["id"], les["rule"])
                continue
            try:
                res = router.chat([{"role": "user", "content": DISTILL_PROMPT.format(raw=raw[:500])}],
                                  tier="fast", max_tokens=80, temperature=0.2)
                rule = self._clean_rule(res.text)
            except Exception as e:  # noqa: BLE001
                log.info("distill: %s", e)
                break
            self.character.set_rule(les["id"], rule if len(rule) >= 8 else les["rule"])
            n += 1
        return n

    def tick(self) -> None:
        try:
            self.neurons.prune()
            self.reflect()
        except Exception:  # noqa: BLE001
            log.exception("mind.tick")

    def status_line(self) -> str:
        st = self.neurons.stats()
        lessons = len(self.character.all_lessons(100))
        voice = "ovoz ✅" if self.transcriber and self.transcriber.available else "ovoz ❌"
        return (f"Aql: {st['neurons']} neyron, {st['synapses']} bog', {lessons} saboq, "
                f"{len(self.skills.all())} skill, {voice}. Xarakter: {T.describe(self.character.all())}")

    # ---- xatolar hisoboti ----
    def error_stats(self, days: int = 7) -> dict[str, int]:
        since = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
        rows = self.db.query("SELECT kind, COUNT(*) n FROM events WHERE ts>=? AND kind IN "
                             "('ai_failed','vision_failed','send_error') GROUP BY kind", (since,))
        return {r["kind"]: int(r["n"]) for r in rows}

    def lessons_text(self) -> str:
        les = self.character.all_lessons(20)
        rows = [f"#{r['id']} {r['rule']} ({'AI' if r['distilled'] else 'xom'}, {r['source']}, ×{r['hits']})" for r in les]
        st = self.error_stats()
        names = {"ai_failed": "AI javob bermadi", "vision_failed": "rasm o'qilmadi", "send_error": "yuborilmadi"}
        tech = ", ".join(f"{names[k]}: {v}" for k, v in st.items()) or "yo'q"
        body = "\n".join(rows) if rows else "Hozircha saboq yo'q. Meni tuzatsangiz («yo'q, aslida...») yoki 👎 bossangiz, o'rganaman."
        return f"📒 Saboqlar (xatolardan):\n{body}\n\nTexnik xatolar (7 kun): {tech}\nO'chirish: /lessons del <id> · /lessons clear"
