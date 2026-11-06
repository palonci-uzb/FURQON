"""MemoryCenter: xotira modullarini bog'laydi va orqa fonda inbox'ni tahlil qiladi."""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from ..ai.persona import system_prompt
from ..ai.router import AllProvidersFailed
from .export import export_vocab
from .extract import (ENRICH_SYSTEM, EXTRACT_SYSTEM, build_batch, parse_enrich, parse_json_obj, sanitize)
from .recall import build_context
from .review import ReviewSession
from .store import MemoryStore
from .suggest import Suggestion, analyze
from .textparse import looks_like_vocab_list, parse_vocab_lines

log = logging.getLogger("furqon.memory")
UTC = timezone.utc
MAX_TRIES = 3
PHOTO_TRIES = 5
MIN_CHARS = 25
BACKOFF_SECONDS = 300
_TOPIC_RE = re.compile(r"^\s*\d{0,3}\s*[–\-—.:]?\s*([A-Z][A-Z &/]{3,40})\s*$")


def detect_topic(text: str) -> str:
    """'3 – EDUCATION' kabi sarlavhadan mavzu nomini oladi."""
    for line in (text or "").splitlines()[:6]:
        m = _TOPIC_RE.match(line.strip())
        if m:
            return m.group(1).strip().title()
    return ""


class MemoryCenter:
    def __init__(self, db, router, tz: ZoneInfo, export_dir: Path | str,
                 send: Callable[[str], None] | None = None, clock: Callable[[], float] = time.monotonic):
        self.db = db
        self.store = MemoryStore(db)
        self.review = ReviewSession(self.store)
        self.router = router
        self.tz = tz
        self.export_dir = Path(export_dir)
        self.send = send
        self._clock = clock
        self._lock = threading.Lock()
        self._backoff_until = 0.0

    def set_sender(self, fn: Callable[[str], None]) -> None:
        self.send = fn

    # ---------- bot uchun ----------
    def ai_ready(self) -> bool:
        return self.router is not None and self.router.active_count() > 0

    def context(self) -> str:
        try:
            return build_context(self.store)
        except Exception:  # noqa: BLE001
            log.exception("xotira konteksti tuzilmadi")
            return ""

    def suggestions_on(self) -> bool:
        return self.db.get_setting("suggest", "1") != "0"

    def suggest(self, text: str) -> list[Suggestion]:
        try:
            return analyze(self.store, text, apply=True) if self.suggestions_on() else self._track_only(text)
        except Exception:  # noqa: BLE001
            log.exception("tavsiya xatosi")
            return []

    def _track_only(self, text: str) -> list[Suggestion]:
        analyze(self.store, text, apply=True)   # ishlatilganlik hisobi baribir yuritiladi, lekin tavsiya yo'q
        return []

    def instant_vocab(self, text: str, inbox_id: int | None = None) -> tuple[int, int, str]:
        """Lug'at ro'yxatini darhol (AI'siz) qo'shadi. (yangi, mavjud, mavzu)"""
        topic = detect_topic(text)
        new = old = 0
        for p in parse_vocab_lines(text):
            _, is_new = self.store.add_vocab(p["word"], p["meaning"], pos=p["pos"], topic=topic, source_id=inbox_id)
            new += is_new
            old += not is_new
        if inbox_id:
            self.db.inbox_mark(inbox_id, "processed")
            self.db.inbox_set_meta(inbox_id, {"mem": "vocab_list", "mem_new": new})
        if new:
            self.export()
        return new, old, topic

    def export(self) -> dict | None:
        try:
            return export_vocab(self.store, self.export_dir)
        except Exception:  # noqa: BLE001
            log.exception("AIOS eksporti yozilmadi")
            return None

    # ---------- orqa fon ----------
    @staticmethod
    def _item_text(row) -> tuple[str, dict]:
        meta = json.loads(row["meta"] or "{}")
        parts = [row["text"] or "", meta.get("ai_text") or "", meta.get("doc_text") or ""]
        return "\n".join(p for p in parts if p.strip()).strip(), meta

    def _bump(self, row, meta: dict, **extra) -> int:
        tries = int(meta.get("mem_tries", 0)) + 1
        self.db.inbox_set_meta(row["id"], {"mem_tries": tries, **extra})
        return tries

    def _ai(self, system: str, user: str, tier: str, max_tokens: int, temperature: float = 0.1) -> str | None:
        """AI chaqiruvi. AllProvidersFailed bo'lsa None qaytaradi va birozga kutadi."""
        if not self.ai_ready():
            return None
        try:
            res = self.router.chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   tier=tier, max_tokens=max_tokens, temperature=temperature)
            return res.text
        except AllProvidersFailed as e:
            log.warning("xotira AI javob bermadi: %s", e)
            self._backoff_until = self._clock() + BACKOFF_SECONDS
            return None

    def process_pending(self, max_items: int = 8) -> dict[str, int]:
        st = {"items": 0, "vocab": 0, "results": 0, "mistakes": 0, "facts": 0, "enriched": 0,
              "skipped": 0, "failed": 0, "advice": 0}
        if not self._lock.acquire(blocking=False):
            return {"busy": 1}
        try:
            candidates: list[tuple[int, str]] = []
            rows_by_id = {}
            result_ids: list[int] = []
            mistake_ids: list[int] = []
            for row in self.db.inbox_pending(60):
                text, meta = self._item_text(row)
                kind = row["kind"]
                if kind in ("voice", "audio", "video") and not text:
                    self.db.inbox_mark(row["id"], "processed")
                    self.db.inbox_set_meta(row["id"], {"mem": "unsupported"})
                    st["skipped"] += 1
                    continue
                if kind in ("photo", "document") and not text:
                    if int(meta.get("mem_tries", 0)) + 1 >= PHOTO_TRIES:
                        self.db.inbox_mark(row["id"], "error")
                        self.db.inbox_set_meta(row["id"], {"mem": "no_text"})
                        st["failed"] += 1
                    else:
                        self._bump(row, meta)
                    continue
                if looks_like_vocab_list(text):
                    topic = detect_topic(text)
                    for p in parse_vocab_lines(text):
                        _, is_new = self.store.add_vocab(p["word"], p["meaning"], pos=p["pos"], topic=topic,
                                                         source_id=row["id"])
                        st["vocab"] += is_new
                    self.db.inbox_mark(row["id"], "processed")
                    self.db.inbox_set_meta(row["id"], {"mem": "vocab_list"})
                    st["items"] += 1
                    continue
                if len(text) < MIN_CHARS:
                    self.db.inbox_mark(row["id"], "processed")
                    self.db.inbox_set_meta(row["id"], {"mem": "short"})
                    st["skipped"] += 1
                    continue
                candidates.append((row["id"], text))
                rows_by_id[row["id"]] = (row, meta)

            if candidates and self.ai_ready() and self._clock() >= self._backoff_until:
                self._extract(candidates[:max_items], rows_by_id, st, result_ids, mistake_ids)
            if self.ai_ready() and self._clock() >= self._backoff_until:
                self._enrich_batch(st)
            if st["vocab"]:
                self.export()
            self._report(st)
            if (st["results"] or st["mistakes"] >= 3) and self.ai_ready() and self._clock() >= self._backoff_until:
                self._advice(st, result_ids, mistake_ids)
        finally:
            self._lock.release()
        return st

    def _extract(self, candidates, rows_by_id, st, result_ids, mistake_ids) -> None:
        batch, used = build_batch(candidates)
        text = self._ai(EXTRACT_SYSTEM, batch, "fast", 1800)
        if text is None:
            return                              # tarmoq/limit: urinishlar hisobiga qo'shilmaydi
        obj = parse_json_obj(text)
        if obj is None:
            for iid in used:
                row, meta = rows_by_id[iid]
                if self._bump(row, meta) >= MAX_TRIES:
                    self.db.inbox_mark(iid, "error")
                    self.db.inbox_set_meta(iid, {"mem": "bad_json"})
                    st["failed"] += 1
            return
        ex = sanitize(obj, set(used))
        single = used[0] if len(used) == 1 else None
        now = datetime.now(UTC)
        for d in ex.vocab:
            _, new = self.store.add_vocab(d["word"], d["meaning"], pos=d["pos"], example=d["example"],
                                          plain=d["plain"], topic=d["topic"], source_id=d["src"] or single, now=now)
            st["vocab"] += new
        for d in ex.results:
            rid = self.store.add_result(exam=d["exam"], section=d["section"], score=d["score"],
                                        max_score=d["max_score"], band=d["band"], taken_on=d["taken_on"],
                                        note=d["note"], source_id=d["src"] or single, now=now)
            if rid:
                st["results"] += 1
                result_ids.append(rid)
        for d in ex.mistakes:
            r = self.store.add_mistake(wrong=d["wrong"], right=d["right"], category=d["category"], note=d["note"],
                                       source_id=d["src"] or single, now=now)
            if r:
                st["mistakes"] += r[1]
                mistake_ids.append(r[0])
        for d in ex.facts:
            if self.store.add_fact(d["text"], d["kind"], d["importance"], d["src"] or single, now=now):
                st["facts"] += 1
        for iid in used:
            self.db.inbox_mark(iid, "processed")
            self.db.inbox_set_meta(iid, {"mem": "done"})
            st["items"] += 1

    def _enrich_batch(self, st) -> None:
        rows = self.store.unenriched(12)
        if not rows:
            return
        listing = "\n".join(f"- {r['word']}" + (f" = {r['meaning']}" if r["meaning"] else "") for r in rows)
        text = self._ai(ENRICH_SYSTEM, listing, "fast", 1500, 0.2)
        if text is None:
            return
        by_word = {d["word"].lower(): d for d in parse_enrich(text)}
        for r in rows:
            d = by_word.get(r["word"].lower())
            if d:
                self.store.enrich(r["id"], pos=d["pos"], meaning=d["meaning"], example=d["example"], plain=d["plain"])
                st["enriched"] += 1
            else:
                # AI shu so'zni qaytarmadi: bir marta yana urinmaslik uchun belgilab qo'yamiz
                self.store.enrich(r["id"])

    def _advice(self, st, result_ids, mistake_ids) -> None:
        lines = []
        for r in self.store.list_results(len(result_ids))[: len(result_ids)]:
            lines.append(f"Natija: {r['exam']} {r['section']} {r['score']}/{r['max_score']} band {r['band']}")
        for m in self.store.list_mistakes(10):
            if m["id"] in mistake_ids:
                lines.append(f"Xato: {m['wrong']} -> {m['right']} {m['note']}")
        if not lines:
            return
        user = ("Ega yangi ma'lumot yubordi:\n" + "\n".join(lines[:12]) +
                "\n\nQisqa (6 gapgacha) o'zbekcha javob yoz: nimasi yaxshi, nimasi zaif, aniq 2 qadam, so'ng "
                "samimiy motivatsiya. Faqat yuqoridagi va xotiradagi ma'lumotga tayan.")
        text = self._ai(system_prompt(self.tz, self.context()), user, "smart", 500, 0.5)
        if text and self.send:
            self._safe_send("🎯 " + text)
            st["advice"] = 1

    def _report(self, st) -> None:
        if not self.send or not (st["vocab"] or st["results"] or st["mistakes"]):
            return
        bits = []
        if st["vocab"]:
            bits.append(f"{st['vocab']} ta so'z")
        if st["results"]:
            bits.append(f"{st['results']} ta natija")
        if st["mistakes"]:
            bits.append(f"{st['mistakes']} ta xato")
        if st["facts"]:
            bits.append(f"{st['facts']} ta fakt")
        self._safe_send("🧠 Xotiraga qo'shildi: " + ", ".join(bits) + ". /memory")

    def _safe_send(self, text: str) -> None:
        try:
            self.send(text)
        except Exception:  # noqa: BLE001
            log.exception("xotira xabari yuborilmadi")

    def run_forever(self, stop: threading.Event, interval: float = 120.0) -> None:
        while not stop.is_set():
            try:
                self.process_pending()
            except Exception:  # noqa: BLE001
                log.exception("xotira aylanishida xato")
            stop.wait(interval)
