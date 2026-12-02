"""Telegram bot: faqat egasiga javob beradi, hamma kelgan narsani inbox'ga saqlaydi."""
from __future__ import annotations

import os
import base64
import contextlib
import hmac
import logging
import re
import threading
import time
from datetime import datetime
from typing import Any

from . import STAGE, STAGE_NAME, __version__
from .ai import AIRouter, AllProvidersFailed
from .ai.persona import system_prompt
from .config import Config
from .db import Database
from .notify import commands as notify_commands
from .life import commands as life_commands
from .connectors import commands as conn_commands
from .control import commands as control_commands
from .memory import commands as memory_commands
from .mind import actions as mind_actions
from .mind import commands as mind_commands
from .mind.voice import VoiceError
from .apps import commands as apps_commands
from .secure import commands as secure_commands
from .plan import commands as plan_commands
from .memory.textparse import looks_like_vocab_list
from .telegram_api import TelegramAPI, TelegramError

log = logging.getLogger("furqon.bot")

HELP = (
    "FURQON buyruqlari:\n"
    "/status: tizim holati\n"
    "/remind <vaqt> <matn>: eslatma (masalan /remind ertaga 9:00 Dentist)\n"
    "/reminders, /cancel <raqam>: eslatmalar\n"
    "/alarm <vaqt>, /alarms: budilnik (ilovada jiringlaydi)\n"
    "/pair: ilovani ulash kodi, /devices: qurilmalar, /testpush: sinov\n"
    "/fallback on|off: ilovaga yetmasa Telegramga ham yozish\n"
    "/today /week /plan /strategy /checkin: kun, tahlil, reja\n"
    "/log <matn>, /undo, /mood, /sleep, /energy: kundalik yozuv (oddiy xabar bilan ham: «7 soat uxladim»)\n"
    "/habit, /goal, /briefing on|off, /target study N\n"
    "/memory: xotira holati, /vocab, /addword, /review (takrorlash), /known, /forgetword\n"
    "/results, /mistakes, /facts, /remember <matn>, /forgetfact <raqam>\n"
    "/aios: lug'atni AIOS uchun fayl qilib olish, /suggest on|off: so'z almashtirish tavsiyasi\n"
    "/process: yangi kelganlarni xotiraga tahlil qilish\n"
    "/connectors, /sync, /task, /tasks, /taskdone, /aiosinfo, /aioscat: AIOS va Discipline bilan ko'prik\n/hisobot [kun], /natija, /mirror: kuzatuv, test natijalari, zaxira\n"
    "/phone, /control, /devname, /phonelog: telefonni boshqarish (ilova ochish, xarita, holat, ekran rasmi)\n"
    "/character, /brain, /lessons: xarakter, neyronlar, xatolardan saboqlar\n"
    "/skill, /s <nom> (yoki !nom): o'z buyruq zanjirlaringiz, /voice: ovozli xabar\n"
    "/providers: AI provayderlar holati\n"
    "/stats: 24 soatlik AI statistikasi\n"
    "/model smart|fast: javob sifati/tezligi\n"
    "/reset: suhbat xotirasini tozalash\n"
    "/meta on|off: javob tagida qaysi AI javob berganini ko'rsatish\n"
    "/inbox: kelgan narsalar (oxirgi 5 ta)\n"
    "/time: hozirgi vaqt\n"
    "/backup: zaxira (Telegram/GitHub ga yuboriladi) · /backups · /restore (fayl bilan) · /security: xavfsizlik tekshiruvi\n"
    "/id: sizning Telegram ID'ingiz\n\n"
    "Menga yozing yoki rasm tashlang. Hammasi saqlanadi."
)

VISION_PROMPT = (
    "Bu rasmda nima bor? Agar matn bo'lsa, uni aniq ko'chirib yoz. "
    "Agar lug'at, test natijasi yoki xatolar bo'lsa, qisqa tahlil qil."
)

KIND_UZ = {"text": "matn", "photo": "rasm", "document": "fayl", "voice": "ovoz",
           "audio": "audio", "video": "video", "other": "boshqa"}


def extract_item(msg: dict) -> dict[str, Any]:
    """Telegram xabaridan inbox elementini ajratib oladi."""
    caption = msg.get("caption") or ""
    base = {"kind": "other", "text": msg.get("text") or caption, "file_id": None,
            "file_name": None, "mime": None, "size": None, "meta": {}}
    if "text" in msg:
        base["kind"] = "text"
    elif "photo" in msg and msg["photo"]:
        best = max(msg["photo"], key=lambda p: p.get("file_size") or (p.get("width", 0) * p.get("height", 0)))
        base.update(kind="photo", file_id=best.get("file_id"), size=best.get("file_size"),
                    meta={"w": best.get("width"), "h": best.get("height")})
    elif "document" in msg:
        d = msg["document"]
        base.update(kind="document", file_id=d.get("file_id"), file_name=d.get("file_name"),
                    mime=d.get("mime_type"), size=d.get("file_size"))
    elif "voice" in msg:
        v = msg["voice"]
        base.update(kind="voice", file_id=v.get("file_id"), mime=v.get("mime_type"),
                    size=v.get("file_size"), meta={"duration": v.get("duration")})
    elif "audio" in msg:
        a = msg["audio"]
        base.update(kind="audio", file_id=a.get("file_id"), file_name=a.get("file_name"),
                    mime=a.get("mime_type"), size=a.get("file_size"), meta={"duration": a.get("duration")})
    elif "video" in msg or "video_note" in msg:
        v = msg.get("video") or msg.get("video_note")
        base.update(kind="video", file_id=v.get("file_id"), mime=v.get("mime_type"),
                    size=v.get("file_size"), meta={"duration": v.get("duration")})
    if msg.get("forward_origin") or msg.get("forward_date"):
        base["meta"]["forwarded"] = True
    return base


class Bot:
    def __init__(self, cfg: Config, db: Database, api: TelegramAPI, router: AIRouter | None = None,
                 notify=None, memory=None, life=None, connectors=None, control=None, mind=None, plan=None, apps=None, backup=None):
        self.backup = backup
        self.apps = apps
        self.plan = plan
        self.mind = mind
        self._tl = threading.local()
        self.control = control
        self.web_files: dict[str, bytes] = {}      # ilova/veb orqali kelgan rasmlar (Telegram file_id o'rniga)
        self.connectors = connectors
        self.notify = notify
        self.memory = memory
        self.life = life
        self.cfg = cfg
        self.db = db
        self.api = api
        self.router = router
        self.started = time.time()
        self.bot_username: str | None = None

    # ---- ega ----
    @property
    def owner_id(self) -> int | None:
        if self.cfg.owner_id is not None:
            return self.cfg.owner_id
        v = self.db.get_setting("owner_id")
        return int(v) if v and v.lstrip("-").isdigit() else None

    def is_owner(self, user_id: int | None) -> bool:
        return user_id is not None and self.owner_id is not None and user_id == self.owner_id

    # ---- yordamchi ----
    @contextlib.contextmanager
    def capture(self):
        """Ichidagi reply()'lar Telegramga ketmaydi, ro'yxatga yig'iladi (AI amallari va ilova chati uchun)."""
        prev = getattr(self._tl, "sink", None)
        sink: list[str] = []
        self._tl.sink = sink
        try:
            yield sink
        finally:
            self._tl.sink = prev

    def run_actions(self, chat_id: int, acts: list[tuple[str, str]]) -> str:
        out = []
        owner = self.owner_id
        if owner is None:
            return ""
        for cmd, arg in acts:
            self._tl.internal = True
            try:
                with self.capture() as sink:
                    self._handle_update({"message": {"message_id": 0, "from": {"id": owner},
                                                     "chat": {"id": chat_id, "type": "private"},
                                                     "text": f"{cmd} {arg}".strip()}})
            finally:
                self._tl.internal = False
            if sink:
                out.append("\n".join(sink))
        return "\n\n".join(out)

    def reply(self, chat_id: int, text: str, markup: dict | None = None) -> None:
        sink = getattr(self._tl, "sink", None)
        if sink is not None:
            sink.append(text)
            return
        try:
            if markup:
                self.api.send_message(chat_id, text, reply_markup=markup)
            else:
                self.api.send_message(chat_id, text)
        except TelegramError as e:
            log.warning("javob yuborilmadi: %s", e)
            self.db.log_event("send_error", str(e))

    def now_local(self) -> str:
        return datetime.now(self.cfg.tz).strftime("%Y-%m-%d %H:%M:%S")

    # ---- buyruqlar ----
    def cmd_status(self, chat_id: int) -> None:
        up = int(time.time() - self.started)
        h, rem = divmod(up, 3600)
        m, s = divmod(rem, 60)
        c = self.db.inbox_counts()
        last_tick = self.db.get_setting("last_tick", "hali yo'q")
        self.reply(
            chat_id,
            f"FURQON v{__version__} | {STAGE}-bosqich: {STAGE_NAME}\n"
            f"Ish vaqti: {h}s {m}d {s}s\n"
            f"Baza: {'OK' if self.db.ping() else 'XATO'} (sxema {self.db.schema_version()})\n"
            f"Inbox: yangi {c['new']}, ishlangan {c['processed']}, xato {c['error']}\n"
            f"AI: {self._ai_summary()}\n"
            f"{self._notify_summary()}\n"
            f"{self._memory_summary()}\n"
            f"{self._life_summary()}\n"
            f"{self.connectors.short_status() if self.connectors else 'Ilovalar: modul yo`q'}\n"
            f"Boshqaruv: {('yoqilgan' if self.control.enabled() else 'o`chiq') if self.control else 'modul yo`q'}\n"
            f"{self.mind.status_line() if self.mind else 'Aql: modul yo`q'}\n"
            f"Oxirgi /tick: {last_tick}\n"
            f"Vaqt: {self.now_local()} ({self.cfg.timezone})",
        )

    def cmd_inbox(self, chat_id: int) -> None:
        rows = self.db.inbox_recent(5)
        if not rows:
            self.reply(chat_id, "Inbox bo'sh.")
            return
        lines = []
        for r in rows:
            preview = (r["text"] or r["file_name"] or "").replace("\n", " ")[:50]
            lines.append(f"#{r['id']} [{KIND_UZ.get(r['kind'], r['kind'])}] {preview}")
        self.reply(chat_id, "Oxirgi kelganlar:\n" + "\n".join(lines))

    # ---- AI ----
    def _ai_summary(self) -> str:
        if self.router is None or self.router.active_count() == 0:
            return "ulanmagan (kalit yo'q)"
        st = self.router.status()
        ok = sum(1 for x in st if x["state"] == "ok")
        return f"{ok}/{self.router.active_count()} provayder tayyor, daraja: {self.tier()}"

    def _memory_summary(self) -> str:
        if self.memory is None:
            return "Xotira: ulanmagan"
        c = self.memory.store.counts()
        return f"Xotira: {c['total']} so'z, {c['facts']} fakt, {c['results']} natija, {c['mistakes']} xato"

    def _life_summary(self) -> str:
        if self.life is None:
            return "Hayot: ulanmagan"
        return f"Hayot: {len(self.life.store.list_habits())} odat, {len(self.life.store.list_goals())} maqsad, " \
               f"rejali xabarlar {'yoqilgan' if self.life.briefing_on() else 'o`chirilgan'}"

    def _notify_summary(self) -> str:
        if self.notify is None:
            return "Bildirishnoma: ulanmagan"
        devs = self.notify.store.list_devices()
        fcm = "FCM tayyor" if self.notify.push.configured else "FCM yo'q"
        return f"Bildirishnoma: {len(devs)} qurilma, {fcm}"

    def tier(self) -> str:
        t = self.db.get_setting("tier", "smart")
        return t if t in ("smart", "fast") else "smart"

    def show_meta(self) -> bool:
        return self.db.get_setting("show_meta", "1") == "1"

    def cmd_providers(self, chat_id: int) -> None:
        if self.router is None:
            self.reply(chat_id, "AI router ulanmagan.")
            return
        icon = {"ok": "🟢", "qisman": "🟡", "dam olmoqda": "🟠", "kalit xato": "🔴", "kalit yo'q": "⚪"}
        lines = []
        for x in self.router.status():
            wait = f" ({x['wait']}s)" if x["wait"] else ""
            lines.append(f"{icon.get(x['state'], '•')} {x['name']}: {x['state']}{wait}")
        self.reply(chat_id, "AI provayderlar:\n" + "\n".join(lines))

    def cmd_stats(self, chat_id: int) -> None:
        rows = self.db.ai_stats(24)
        if not rows:
            self.reply(chat_id, "Oxirgi 24 soatda AI chaqiruvi bo'lmagan.")
            return
        lines = [f"{r['provider']}: {r['ok']} ok, {r['fail']} xato, ~{r['avg_ms'] or 0} ms, "
                 f"{r['tin']}+{r['tout']} token" for r in rows]
        self.reply(chat_id, "Oxirgi 24 soat:\n" + "\n".join(lines))

    def _meta_line(self, res) -> str:
        if not self.show_meta():
            return ""
        fb = f" · {len(res.attempts)} ta o'tkazildi" if res.attempts else ""
        return f"\n\n[{res.provider} · {res.model} · {res.latency_ms / 1000:.1f}s{fb}]"

    def _ai_unavailable(self) -> bool:
        return self.router is None or self.router.active_count() == 0

    def _mem_extra(self, user_text: str = "") -> str:
        parts = [self.memory.context() if self.memory else "", self.life.context() if self.life else "",
                 self.connectors.context() if self.connectors else "",
                 self.mind.context(user_text) if self.mind else "", self.plan.context() if self.plan else "",
                 self.apps.context() if self.apps else ""]
        return "\n\n".join(p for p in parts if p)

    def _suggest_suffix(self, text: str) -> str:
        if not self.memory:
            return ""
        sug = self.memory.suggest(text)
        return ("\n\n" + "\n".join(x.line() for x in sug)) if sug else ""

    def record_live_turn(self, user_text: str, assistant_text: str = "") -> int | None:
        """Jonli ovozli suhbat navbatini xotiraga yozadi (oddiy chat bilan bir xil quvur:
        inbox -> xotira/hayot jurnali -> neyronlar -> suhbat tarixi). Jonli suhbat endi yo'qolmaydi."""
        owner = self.owner_id
        user_text = (user_text or "").strip()[:4000]
        if owner is None or not user_text:
            return None
        item_id = self.db.add_inbox(owner, int(time.time() * 1000) % 2_000_000_000, kind="text", text=user_text,
                                    meta={"mem": "short", "src": "live"})
        try:
            if self.life and item_id:
                self.life.autolog(user_text, item_id)
            if self.mind:
                self.mind.observe_user(user_text)
        except Exception:  # noqa: BLE001
            log.exception("live: xotira yozish")
        self.db.conv_add(owner, "user", user_text)
        if (assistant_text or "").strip():
            self.db.conv_add(owner, "assistant", assistant_text.strip()[:4000])
        self.db.conv_trim(owner)
        return item_id

    def ai_chat(self, chat_id: int, user_text: str, inbox_id: int | None, logged: str = "") -> None:
        tip = self._suggest_suffix(user_text) + (f"\n\n{logged}" if logged else "")
        if self._ai_unavailable():
            self.reply(chat_id, f"Saqlandi #{inbox_id}. AI ulanmagan: .env ga kamida bitta kalit yozing "
                                f"(masalan GROQ_API_KEY)." + tip)
            return
        recent = self.db.conv_recent(chat_id, 12)
        prefix = ""
        if self.mind:
            prev = next((m["content"] for m in reversed(recent) if m["role"] == "assistant"), None)
            obs = self.mind.observe_user(user_text, prev)
            if obs["refusal"]:
                self.reply(chat_id, obs["refusal"])
                return
            if obs["correction"] and self.mind.feedback_ui():
                prefix = "📒 Xatoni yozib qo'ydim, keyingi safar e'tibor beraman.\n\n"
        self.api.send_chat_action(chat_id, "typing")
        extra = self._mem_extra(user_text) + ("\n\n" + mind_actions.CATALOG if self.mind else "")
        messages = ([{"role": "system", "content": system_prompt(self.cfg.tz, extra)}]
                    + recent + [{"role": "user", "content": user_text}])
        try:
            res = self.router.chat(messages, tier=self.tier())
        except AllProvidersFailed as e:
            log.warning("AI javob bermadi: %s", e)
            self.db.log_event("ai_failed", str(e))
            self.reply(chat_id, f"AI hozir javob bermadi, xabaringiz saqlandi (#{inbox_id}). "
                                f"Birozdan keyin qayta yozing. /providers" + tip)
            return
        text, acts = mind_actions.extract(res.text) if self.mind else (res.text, [])
        done = self.run_actions(chat_id, acts) if acts else ""
        self.db.conv_add(chat_id, "user", user_text)
        self.db.conv_add(chat_id, "assistant", text + (f"\n[bajarildi: {', '.join(c for c, _ in acts)}]" if acts else ""))
        self.db.conv_trim(chat_id)
        res.text = text + (f"\n\n⚙️ {done}" if done else "")
        markup = None
        if self.mind and self.mind.feedback_ui():
            rid = self.mind.record_reply(chat_id, user_text, res.text)
            markup = {"inline_keyboard": [[{"text": "👍", "callback_data": f"fb:up:{rid}"},
                                           {"text": "👎", "callback_data": f"fb:dn:{rid}"}]]}
        self.reply(chat_id, prefix + res.text + tip + self._meta_line(res), markup)

    def ai_vision(self, chat_id: int, item: dict, inbox_id: int | None) -> None:
        if self._ai_unavailable():
            self.reply(chat_id, f"Qabul qildim ✅ #{inbox_id} (rasm). AI ulanmagan, o'qiy olmadim.")
            return
        self.api.send_chat_action(chat_id, "typing")
        try:
            fid = str(item["file_id"] or "")
            raw = self.web_files.pop(fid) if fid.startswith("web:") and fid in self.web_files else self.api.download_file(fid)
        except (TelegramError, KeyError) as e:
            self.reply(chat_id, f"Rasm saqlandi #{inbox_id}, lekin yuklab bo'lmadi: {e}")
            return
        prompt = item["text"].strip() or VISION_PROMPT
        mime = item.get("mime") or "image/jpeg"
        url = f"data:{mime};base64,{base64.b64encode(raw).decode()}"
        if self.plan:
            plan_msg = self.plan.from_image(url, item["text"])
            if plan_msg:
                self.db.conv_add(chat_id, "user", f"[kun rejasi rasmi yubordim] {item['text']}".strip())
                self.db.conv_add(chat_id, "assistant", plan_msg)
                self.reply(chat_id, plan_msg)
                return
        messages = [
            {"role": "system", "content": system_prompt(self.cfg.tz, self._mem_extra())},
            {"role": "user", "content": [{"type": "text", "text": prompt},
                                         {"type": "image_url", "image_url": {"url": url}}]},
        ]
        try:
            res = self.router.chat(messages, tier="vision", max_tokens=1200)
        except AllProvidersFailed as e:
            log.warning("Vision ishlamadi: %s", e)
            self.db.log_event("vision_failed", str(e))
            self.reply(chat_id, f"Rasm saqlandi #{inbox_id}, lekin hozir o'qiy olmadim "
                                f"(rasm o'qiydigan provayder band yoki yo'q).")
            return
        if inbox_id:
            self.db.inbox_set_meta(inbox_id, {"ai_text": res.text[:4000], "ai_provider": res.provider})
        self.db.conv_add(chat_id, "user", f"[rasm yubordim] {item['text']}".strip())
        self.db.conv_add(chat_id, "assistant", res.text)
        self.db.conv_trim(chat_id)
        self.reply(chat_id, res.text + self._meta_line(res))

    def cmd_backup(self, chat_id: int) -> None:
        stamp = datetime.now(self.cfg.tz).strftime("%Y%m%d_%H%M%S")
        dest = self.cfg.db_path.parent / "backups" / f"furqon_{stamp}.db"
        try:
            self.db.backup_to(dest)
            kb = dest.stat().st_size / 1024
            self.db.log_event("backup", str(dest.name))
            self.reply(chat_id, f"Zaxira tayyor: {dest.name} ({kb:.0f} KB)")
        except Exception as e:  # noqa: BLE001
            log.exception("backup xatosi")
            self.reply(chat_id, f"Zaxira xatosi: {type(e).__name__}")

    def cmd_claim(self, chat_id: int, user_id: int | None, arg: str) -> None:
        if self.owner_id is not None:
            self.reply(chat_id, "Ega allaqachon belgilangan.")
            return
        if not self.cfg.setup_pin or not hmac.compare_digest(arg.strip(), self.cfg.setup_pin):
            self.db.log_event("claim_failed", f"user={user_id}")
            self.reply(chat_id, "PIN noto'g'ri.")
            return
        self.db.set_setting("owner_id", str(user_id))
        self.db.log_event("owner_claimed", f"user={user_id}")
        self.reply(chat_id, "Siz FURQON egasi sifatida saqlandingiz. Endi faqat sizga javob beraman.")

    def handle_callback(self, cb: dict) -> None:
        """Inline tugmalar (hozircha faqat telefon buyrug'ini tasdiqlash). Faqat ega bosa oladi."""
        user_id = (cb.get("from") or {}).get("id")
        data = str(cb.get("data") or "")
        if self.mind and self.is_owner(user_id) and data.startswith("fb:"):
            self._handle_feedback(cb, data)
            return
        m = re.fullmatch(r"cmd:(yes|no):(\d{1,9})", data)
        answer = getattr(self.api, "answer_callback_query", None)
        if not self.is_owner(user_id) or not m or self.control is None:
            if answer:
                try:
                    answer(cb.get("id"), "")
                except TelegramError:
                    pass
            return
        res = self.control.confirm(int(m.group(2)), m.group(1) == "yes")
        chat_id = ((cb.get("message") or {}).get("chat") or {}).get("id")
        if answer:
            try:
                answer(cb.get("id"), res[:150])
            except TelegramError:
                pass
        if chat_id is not None:
            self.reply(chat_id, res)

    def _handle_feedback(self, cb: dict, data: str) -> None:
        m = re.fullmatch(r"fb:(up|dn|why):(\d{1,9})(?::(long|short|tone|wrong))?", data)
        msg = cb.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        text = ""
        markup = None
        if m:
            kind, rid, why = m.group(1), int(m.group(2)), m.group(3) or ""
            if kind == "up":
                text = self.mind.feedback(rid, 1)
            elif kind == "dn":
                text = "Nima yoqmadi?"
                markup = {"inline_keyboard": [[
                    {"text": "Uzun", "callback_data": f"fb:why:{rid}:long"},
                    {"text": "Qisqa", "callback_data": f"fb:why:{rid}:short"},
                    {"text": "Ohang", "callback_data": f"fb:why:{rid}:tone"},
                    {"text": "Xato", "callback_data": f"fb:why:{rid}:wrong"}]]}
            elif why:
                text = self.mind.feedback(rid, -1, why)
        try:
            self.api.answer_callback_query(cb.get("id"), text[:150])
            if chat_id is not None and msg.get("message_id") is not None and markup is None:
                self.api.clear_markup(chat_id, msg["message_id"])
        except (TelegramError, AttributeError):
            pass
        if markup and chat_id is not None:
            self.reply(chat_id, text, markup)

    def _handle_voice(self, chat_id: int, msg: dict, item: dict) -> str | None:
        """Ovozli xabarni matnga aylantiradi. None = to'xtatildi (sababi aytilgan)."""
        t = self.mind.transcriber if self.mind else None
        if t is None or not t.available:
            self.reply(chat_id, "🎤 Ovoz qabul qilindi, lekin matnga aylantira olmayman: GROQ_API_KEY yo'q. "
                                "Fayl saqlandi.")
            return None
        dur = (item.get("meta") or {}).get("duration") or 0
        if dur > self.mind.voice_max_s() or (item.get("size") or 0) > 20 * 1024 * 1024:
            self.reply(chat_id, f"🎤 Ovoz juda uzun ({dur} s). Eng ko'pi {self.mind.voice_max_s()} s.")
            return None
        self.api.send_chat_action(chat_id, "typing")
        try:
            raw = self.api.download_file(item["file_id"], max_bytes=20 * 1024 * 1024)
            txt = t.transcribe(raw, item.get("file_name") or "voice.ogg", self.mind.voice_lang())
        except (TelegramError, VoiceError) as e:
            self.db.log_event("voice_failed", str(e)[:200])
            self.reply(chat_id, f"🎤 Matnga aylantirib bo'lmadi: {e}")
            return None
        txt = txt.strip().lstrip("/!").strip()
        if not txt:
            self.reply(chat_id, "🎤 Ovozda gap eshitilmadi.")
            return None
        self.reply(chat_id, f"🎤 «{txt[:500]}»")
        return txt

    # ---- asosiy ishlov ----
    def handle_update(self, update: dict) -> None:
        self._hint = None
        self._handle_update(update)
        hint, self._hint = self._hint, None
        if hint:
            self.reply(hint[0], hint[1])

    def _handle_update(self, update: dict) -> None:
        cb = update.get("callback_query")
        if cb:
            self.handle_callback(cb)
            return
        msg = update.get("message")
        if not msg:
            return  # edited_message va h.k.
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        user_id = (msg.get("from") or {}).get("id")
        if chat_id is None:
            return
        text = (msg.get("text") or "").strip()

        cmd, _, arg = ("", "", "")
        if text.startswith("/"):
            head, _, arg = text.partition(" ")
            cmd = head.split("@")[0].lower()
            # Slash-buyruqlar olib tashlangan: faqat egalikni da'vo qilish ishlaydi, qolgani oddiy gap sifatida AI'ga boradi.
            if cmd not in ("/start", "/claim", "/id", "/pair") and os.environ.get("FURQON_LEGACY_COMMANDS") != "1":
                cmd, arg = "", ""

        # Hamma uchun ochiq: faqat o'z ID'ni ko'rish va egalikni da'vo qilish
        if cmd == "/id":
            self.reply(chat_id, f"Sizning Telegram ID: {user_id}")
            return
        if cmd == "/claim":
            self.cmd_claim(chat_id, user_id, arg)
            return

        if not self.is_owner(user_id):
            self.db.log_event("unauthorized", f"user={user_id} chat_type={chat.get('type')}")
            if self.owner_id is None and cmd == "/start":
                self.reply(chat_id, "Ega hali belgilanmagan. /claim <PIN> yuboring yoki .env'ga OWNER_ID yozing.")
            return  # begonalarga javob bermaymiz

        if secure_commands.handle_document(self, msg, chat_id):
            return
        if self.mind and cmd and mind_commands._depth == 0 and cmd != "/s" and not getattr(self._tl, "internal", False):
            self.mind.skills.log_cmd(cmd)
            sug = self.mind.skills.suggestion()
            if sug:
                self._hint = (chat_id, sug)
        if cmd in ("/start", "/help"):
            self.reply(chat_id, f"Salom! Men FURQON.\n\n{HELP}")
        elif cmd == "/status":
            self.cmd_status(chat_id)
        elif cmd == "/inbox":
            self.cmd_inbox(chat_id)
        elif cmd == "/time":
            self.reply(chat_id, f"Hozir: {self.now_local()} ({self.cfg.timezone})")
        elif cmd == "/ping":
            self.reply(chat_id, "pong")
        elif notify_commands.handle(self, chat_id, cmd, arg):
            pass
        elif memory_commands.handle(self, chat_id, cmd, arg):
            pass
        elif life_commands.handle(self, chat_id, cmd, arg):
            pass
        elif conn_commands.handle(self, chat_id, cmd, arg):
            pass
        elif control_commands.handle(self, chat_id, cmd, arg):
            pass
        elif mind_commands.handle(self, chat_id, cmd, arg):
            pass
        elif plan_commands.handle(self, chat_id, cmd, arg):
            pass
        elif apps_commands.handle(self, chat_id, cmd, arg):
            pass
        elif secure_commands.handle(self, chat_id, cmd, arg):
            pass
        elif cmd == "/providers":
            self.cmd_providers(chat_id)
        elif cmd == "/stats":
            self.cmd_stats(chat_id)
        elif cmd == "/reset":
            n = self.db.conv_clear(chat_id)
            self.reply(chat_id, f"Suhbat xotirasi tozalandi ({n} ta xabar). Inbox'dagilar saqlanib qoladi.")
        elif cmd == "/model":
            v = arg.strip().lower()
            if v in ("smart", "fast"):
                self.db.set_setting("tier", v)
                self.reply(chat_id, f"Daraja: {v}")
            else:
                self.reply(chat_id, f"Hozirgi daraja: {self.tier()}. O'zgartirish: /model smart yoki /model fast")
        elif cmd == "/meta":
            v = arg.strip().lower()
            if v in ("on", "off"):
                self.db.set_setting("show_meta", "1" if v == "on" else "0")
                self.reply(chat_id, f"Meta qator: {v}")
            else:
                self.reply(chat_id, "/meta on yoki /meta off")
        elif cmd:
            self.reply(chat_id, "Bu buyruqni bilmayman. /help")
        else:
            item = extract_item(msg)
            if self.mind and item["kind"] == "text":
                sm = re.fullmatch(r"!([a-z0-9_]{2,20})", item["text"].strip().lower())
                if sm:
                    mind_commands.run_skill(self, chat_id, sm.group(1))
                    return
            if self.mind and item["kind"] in ("voice", "audio"):
                txt = self._handle_voice(chat_id, msg, item)
                if txt is None:
                    self.db.add_inbox(chat_id, msg.get("message_id"), **item)
                    return
                new = {k: v for k, v in msg.items() if k not in ("voice", "audio")}
                new["text"] = txt
                self._handle_update({"message": new})
                return
            # takrorlash seansi davomida matn javob hisoblanadi (inbox'ga tushmaydi)
            if self.memory and item["kind"] == "text" and self.memory.review.active():
                self.reply(chat_id, self.memory.review.answer(item["text"]))
                return
            if item["kind"] == "text" and control_commands.try_intent(self, chat_id, item["text"]):
                return  # telefon buyrug'i (tasdiq so'raladi); inbox'ga tushmaydi, jurnali /phonelog da
            if self.plan and item["kind"] == "text":
                rep = self.plan.try_report(item["text"]) or (self.plan.answer(item["text"]) if self.plan.has_draft() else None)
                if rep:
                    self.db.conv_add(chat_id, "user", item["text"])
                    self.db.conv_add(chat_id, "assistant", rep)
                    self.reply(chat_id, rep)
                    return
            item_id = self.db.add_inbox(chat_id, msg.get("message_id"), **item)
            if item_id is None:
                return  # takroriy xabar
            self.db.log_event("inbox", f"#{item_id} {item['kind']}")
            is_image = item["kind"] == "photo" or (item["kind"] == "document" and
                                                   (item.get("mime") or "").startswith("image/"))
            if self.memory and self._try_vocab_list(chat_id, item, item_id):
                return
            logged = ""
            if self.life and item["kind"] == "text":
                auto = self.life.autolog(item["text"], item_id)
                if auto.pure:
                    if self.mind:
                        self.mind.neurons.observe(item["text"])
                    self.db.inbox_mark(item_id, "processed")
                    self.reply(chat_id, auto.text)
                    return
                logged = auto.text
            if self.router is None:
                self.reply(chat_id, f"Qabul qildim ✅ #{item_id} ({KIND_UZ.get(item['kind'], item['kind'])})")
            elif item["kind"] == "text":
                self.ai_chat(chat_id, item["text"], item_id, logged)
            elif is_image:
                self.ai_vision(chat_id, item, item_id)
            else:
                self.reply(chat_id, f"Qabul qildim ✅ #{item_id} ({KIND_UZ.get(item['kind'], item['kind'])}). "
                                    f"Bu turni hali tahlil qilmayman, saqlab qo'ydim.")

    TEXT_DOC_EXT = (".txt", ".csv", ".md", ".tsv")

    def _try_vocab_list(self, chat_id: int, item: dict, inbox_id: int) -> bool:
        """Matn yoki matnli fayl lug'at ro'yxati bo'lsa, AI'siz darhol xotiraga qo'shadi."""
        text = item["text"] if item["kind"] == "text" else ""
        if item["kind"] == "document":
            name = (item.get("file_name") or "").lower()
            textual = (item.get("mime") or "").startswith("text/") or name.endswith(self.TEXT_DOC_EXT)
            if not textual or (item.get("size") or 0) > 300_000:
                return False
            try:
                text = self.api.download_file(item["file_id"], max_bytes=300_000).decode("utf-8", "replace")
            except TelegramError as e:
                self.reply(chat_id, f"Fayl saqlandi #{inbox_id}, lekin o'qib bo'lmadi: {e}")
                return True
            self.db.inbox_set_meta(inbox_id, {"doc_text": text[:20000]})
        if not looks_like_vocab_list(text):
            return False
        new, old, topic = self.memory.instant_vocab(text, inbox_id)
        c = self.memory.store.vocab_counts()
        msg = f"📚 {new} ta yangi so'z lug'atga qo'shildi" + (f" (mavzu: {topic})" if topic else "")
        if old:
            msg += f", {old} tasi avvaldan bor edi"
        msg += (f". Jami: {c['total']} ta.\n/review: takrorlash, /vocab: ro'yxat.\n"
                f"AIOS uchun fayllar yangilandi (/aios). Ma'no, misol va oddiy muqobillar keyin avtomatik to'ldiriladi.")
        self.reply(chat_id, msg)
        return True

    # ---- polling ----
    def run(self, stop: threading.Event) -> None:
        offset_s = self.db.get_setting("tg_offset")
        offset = int(offset_s) if offset_s and offset_s.isdigit() else None

        try:
            me = self.api.get_me()
            self.bot_username = me.get("username")
            log.info("Bot ulandi: @%s", self.bot_username)
            self.api.delete_webhook()
        except TelegramError as e:
            log.error("Botga ulanib bo'lmadi: %s", e)
            if e.code == 401:
                log.error("Token noto'g'ri yoki bekor qilingan. .env'dagi TELEGRAM_BOT_TOKEN'ni tekshiring.")
                return

        backoff = 1.0
        while not stop.is_set():
            try:
                updates = self.api.get_updates(offset, timeout=25)
                backoff = 1.0
            except TelegramError as e:
                if e.code == 401:
                    log.error("Token yaroqsiz, to'xtayapman.")
                    return
                wait = 5 if e.code == 409 else backoff
                log.warning("getUpdates xatosi: %s (%ss kutaman)", e, wait)
                stop.wait(wait)
                backoff = min(backoff * 2, 60)
                continue

            for upd in updates:
                try:
                    self.handle_update(upd)
                except Exception:  # noqa: BLE001
                    log.exception("update ishlovida xato")
                    self.db.log_event("handler_error", str(upd.get("update_id")))
                offset = upd["update_id"] + 1
                self.db.set_setting("tg_offset", str(offset))
