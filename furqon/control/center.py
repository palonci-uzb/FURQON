"""ControlCenter: egasining buyrug'ini xavfsiz tarzda o'z telefon(lar)iga yetkazadi.

Xavfsizlik qatlamlari (hammasi bajarilishi shart):
  1. global kalit  (/control on|off, standart: O'CHIQ)
  2. har telefon uchun alohida ruxsat (/control <telefon> on)
  3. telefondagi ilovaning o'z kaliti (ilova 'control' ruxsatini serverga bildiradi)
  4. ekran rasmi uchun alohida ruxsat (standart O'CHIQ) + har safar tasdiq
  5. faqat whitelist amallar (actions.py), parametrlari tekshiriladi
  6. 120 soniyadan eski buyruq bajarilmaydi, soatiga 20 tadan ko'p emas
  7. hamma narsa jurnalga yoziladi (/phonelog)
Buyruqni FAQAT egasining o'z xabari yaratadi (slash yoki oddiy gap). AI javobi/fayl ichidagi matn yaratolmaydi.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone

from . import actions as A
from .store import ControlStore, parse

log = logging.getLogger("furqon.control")
UTC = timezone.utc
TTL_S = 120
MAX_PER_HOUR = 20


class ControlCenter:
    def __init__(self, db, notify, tg=None):
        """notify: NotificationCenter (store + push). tg: .text(str), .photo(bytes, caption), .ask(text, [(label, data)])"""
        self.db, self.notify, self.tg = db, notify, tg
        self.store = ControlStore(db)

    def set_tg(self, tg) -> None:
        self.tg = tg

    # ---------- ishonch oynasi ----------
    TRUST_MINUTES = (0, 5, 10, 60)

    def trust_until(self, device_id: str) -> float:
        try:
            return float(self.db.get_setting(f"trust_{device_id}", "0") or 0)
        except ValueError:
            return 0.0

    def trust_active(self, device_id: str) -> bool:
        return self.trust_until(device_id) > time.time()

    def set_trust(self, device_id: str, minutes: int) -> float:
        """Egasi o'z telefonida bosadi. Muddat tugagach hamma narsa o'z-o'zidan yopiladi."""
        if minutes not in self.TRUST_MINUTES:
            raise ValueError("5, 10 yoki 60 daqiqa")
        until = time.time() + minutes * 60 if minutes else 0.0
        self.db.set_setting(f"trust_{device_id}", str(until))
        self.db.log_event("trust", f"{device_id[:8]} {minutes} daqiqa")
        if not minutes:
            self.store.cancel_open(device_id)
        return until

    def trust_text(self, dev) -> str:
        left = int(self.trust_until(dev["id"]) - time.time())
        return f"ishonch oynasi {left // 60 + 1} daqiqa qoldi" if left > 0 else "ishonch oynasi yopiq"

    # ---------- global ----------
    def enabled(self) -> bool:
        return (self.db.get_setting("control_global", "off") or "off") == "on"

    def set_enabled(self, on: bool) -> str:
        self.db.set_setting("control_global", "on" if on else "off")
        if not on:
            for d in self.devices():
                self.db.set_setting(f"trust_{d['id']}", "0")           # global o'chirgich ishonch oynalarini ham yopadi
            n = self.store.cancel_open()
            return f"Masofaviy boshqaruv O'CHIRILDI. Kutilayotgan {n} ta buyruq bekor qilindi."
        return ("Masofaviy boshqaruv YOQILDI. Endi har telefon uchun alohida ruxsat bering: /control <telefon> on\n"
                "Hech qachon o'zi yoqilmaydi, o'chirish: /control off")

    # ---------- qurilmalar ----------
    def devices(self):
        return self.notify.store.list_devices()

    def label(self, dev) -> str:
        return self.store.ctl(dev["id"])["alias"] or dev["name"]

    def resolve(self, hint: str = "") -> tuple[object | None, str]:
        devs = self.devices()
        if not devs:
            return None, "Hech qaysi telefon ulanmagan. Avval /pair."
        hint = (hint or "").strip().lower()
        if not hint:
            usable = [d for d in devs if self.store.ctl(d["id"])["allowed"]]
            if len(usable) == 1:
                return usable[0], ""
            if len(devs) == 1:
                return devs[0], ""
            main = self.db.get_setting("control_main", "")
            for d in devs:
                if d["id"] == main:
                    return d, ""
            return None, "Qaysi telefon? " + self.names_hint(devs)
        if hint.isdigit() and 1 <= int(hint) <= len(devs):
            return devs[int(hint) - 1], ""
        exact = [d for d in devs if hint in (self.label(d).lower(), d["name"].lower(), d["id"])]
        part = exact or [d for d in devs if hint in self.label(d).lower() or hint in d["name"].lower() or d["id"].startswith(hint)]
        if len(part) == 1:
            return part[0], ""
        return None, ("Bir nechta telefon mos keldi. " if part else f"«{hint}» topilmadi. ") + self.names_hint(devs)

    def names_hint(self, devs) -> str:
        return "Telefonlar: " + ", ".join(f"{i}) {self.label(d)}" for i, d in enumerate(devs, 1))

    # ---------- ruxsat darvozasi ----------
    def gate(self, dev, action: str) -> str | None:
        if self.trust_active(dev["id"]):
            return None            # egasi o'z telefonida oynani yoqqan: so'rovsiz, limitsiz (muddat tugaguncha)
        if action in A.TRUST_ONLY:
            return (f"«{self.label(dev)}»da ishonch oynasi yopiq. Egasi telefonda FURQON > Sozlamalar > "
                    f"«Ishonch oynasi»ni yoqsin.")
        if not self.enabled():
            return "Masofaviy boshqaruv o'chiq. Yoqish: /control on"
        ctl = self.store.ctl(dev["id"])
        name = self.label(dev)
        if not ctl["allowed"]:
            return f"«{name}» uchun boshqaruv ruxsati yo'q. Berish: /control {name} on"
        caps = self.notify.store.caps(dev["id"])
        if not caps.get("control"):
            return f"«{name}» telefonidagi FURQON ilovasida «Masofaviy boshqaruv» o'chiq. Ilovada yoqing."
        if action == "screenshot":
            if not ctl["screenshot"]:
                return f"Ekran rasmi «{name}» uchun o'chiq. Yoqish: /control {name} screenshot on"
            if not caps.get("screenshot"):
                return f"«{name}» ekran rasmiga tayyor emas (Maxsus imkoniyatlar yoqilmagan yoki Android 11 dan past)."
        if self.store.recent_count(dev["id"], 60) >= MAX_PER_HOUR:
            return f"«{name}» uchun soatiga {MAX_PER_HOUR} ta buyruq limiti to'ldi."
        return None

    # ---------- buyruq yaratish ----------
    def submit(self, action: str, params: dict | None, hint: str = "", source: str = "slash",
               confirm: bool = False) -> str:
        try:
            clean = A.validate(action, params)
        except A.BadParams as e:
            return f"Buyruq noto'g'ri: {e}"
        dev, err = self.resolve(hint)
        if dev is None:
            return err
        err = self.gate(dev, action)
        if err:
            return err
        need = (confirm or action in A.ALWAYS_CONFIRM) and not self.trust_active(dev["id"])
        name = self.label(dev)
        if need:
            cid = self.store.add(dev["id"], action, clean, source, "awaiting", TTL_S)
            text = f"«{name}» telefonida {A.describe(action, clean)}?"
            if self.tg:
                self.tg.ask(text, [("Ha, bajar", f"cmd:yes:{cid}"), ("Yo'q", f"cmd:no:{cid}")])
            return f"Tasdiq kutilmoqda (#{cid}). Tugmani bosing yoki /yes {cid} · /no {cid}"
        cid = self.store.add(dev["id"], action, clean, source, "queued", TTL_S)
        return self._dispatch(cid, dev)

    def enqueue(self, hint_or_dev, action: str, params: dict | None, source: str = "agent") -> tuple[int | None, str]:
        """Agent/Live uchun: tasdiqsiz navbatga qo'yadi (gate va whitelist baribir tekshiriladi). (id, xato)."""
        try:
            clean = A.validate(action, params)
        except A.BadParams as e:
            return None, f"noto'g'ri: {e}"
        dev = hint_or_dev
        if isinstance(hint_or_dev, str):
            dev, err = self.resolve(hint_or_dev)
            if dev is None:
                return None, err
        err = self.gate(dev, action)
        if err:
            return None, err
        return self.store.add(dev["id"], action, clean, source, "queued", TTL_S), ""

    def wait_result(self, cid: int, timeout_s: float = 15.0) -> tuple[str, str]:
        end = time.time() + timeout_s
        while time.time() < end:
            c = self.store.get(cid)
            if c is not None and c["status"] in ("done", "failed", "denied", "expired", "cancelled"):
                return c["status"], c["result"] or ""
            time.sleep(0.4)
        return "timeout", "telefon javob bermadi (ishonch oynasi yoqiqmi, internet bormi?)"

    def confirm(self, cid: int, yes: bool) -> str:
        c = self.store.get(cid)
        if c is None or c["status"] != "awaiting":
            return "Bu buyruq endi kutilmayapti (bajarilgan, bekor yoki muddati o'tgan)."
        if not yes:
            self.store.set_status(cid, "cancelled", "rad etildi")
            return "Bekor qilindi."
        dev = self.notify.store.get_device(c["device_id"])
        if dev is None or not dev["enabled"]:
            self.store.set_status(cid, "failed", "telefon o'chirilgan")
            return "Telefon topilmadi."
        err = self.gate(dev, c["action"])           # tasdiq paytida ham ruxsatlar qayta tekshiriladi
        if err:
            self.store.set_status(cid, "cancelled", err)
            return err
        self.store.activate(cid, TTL_S)
        return self._dispatch(cid, dev)

    def _dispatch(self, cid: int, dev) -> str:
        c = self.store.get(cid)
        name = self.label(dev)
        token = dev["fcm_token"]
        if token and getattr(self.notify.push, "configured", False):
            res = self.notify.push.send(token, {"kind": "command", "id": str(cid), "action": c["action"]}, high=True)
            if res.ok:
                return f"#{cid} «{name}» telefoniga yuborildi: {A.describe(c['action'], json.loads(c['params']))}"
            if res.invalid_token:
                self.notify.store.clear_fcm(dev["id"], res.error)
            return (f"#{cid} navbatga qo'yildi, lekin push yetmadi ({res.error}). Telefon 2 daqiqa ichida ilovani "
                    f"ochsa/sinxronlasa bajaradi.")
        return (f"#{cid} navbatga qo'yildi, lekin push (FCM) sozlanmagan. Telefon 2 daqiqa ichida ilovani ochsa/sinxronlasa "
                f"bajaradi.")

    # ---------- telefon tomoni ----------
    def fetch_for_device(self, device_id: str) -> list[dict]:
        out = []
        for c in self.store.queued_for(device_id):
            if c["status"] == "queued":
                self.store.set_status(c["id"], "sent", sent_ts=datetime.now(UTC).isoformat(timespec="seconds"))
            out.append({"id": c["id"], "action": c["action"], "params": json.loads(c["params"]), "expires": c["expires"]})
        return out

    def report(self, device_id: str, cid: int, status: str, text: str) -> tuple[bool, str]:
        c = self.store.get(cid)
        if c is None or c["device_id"] != device_id:
            return False, "not_found"
        if c["status"] not in ("sent", "queued"):
            return False, "not_active"
        if status not in ("done", "failed", "denied"):
            return False, "bad_status"
        keep = 6000 if c["action"] == "ui_snapshot" else 300
        self.store.set_status(cid, status, text, maxlen=keep)
        dev = self.notify.store.get_device(device_id)
        if self.tg and dev is not None and c["action"] != "screenshot" and c["source"] != "agent":
            mark = {"done": "✔", "failed": "✖", "denied": "⛔"}[status]
            self.tg.text(f"{mark} {self.label(dev)}: {text or A.LABEL.get(c['action'], c['action'])}")
        return True, ""

    def accept_screenshot(self, device_id: str, cid: int, data: bytes) -> tuple[bool, str]:
        c = self.store.get(cid)
        if c is None or c["device_id"] != device_id or c["action"] != "screenshot":
            return False, "not_found"
        if c["status"] not in ("sent", "queued"):
            return False, "not_active"
        if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"):
            return False, "not_image"
        if not self.store.ctl(device_id)["screenshot"] or not self.enabled():
            self.store.set_status(cid, "denied", "ruxsat o'chirilgan edi, rasm tashlandi")
            return False, "forbidden"
        dev = self.notify.store.get_device(device_id)
        if self.tg:
            self.tg.photo(data, f"📱 {self.label(dev)}: ekran rasmi")     # saqlanmaydi: faqat Telegramga uzatiladi
        self.store.set_status(cid, "done", f"rasm yuborildi ({len(data) // 1024} KB)")
        return True, ""

    # ---------- boshqaruv buyruqlari ----------
    def set_flags(self, hint: str, what: str, on: bool) -> str:
        dev, err = self.resolve(hint)
        if dev is None:
            return err
        name = self.label(dev)
        if what == "screenshot":
            if on and not self.store.ctl(dev["id"])["allowed"]:
                return f"Avval «{name}» uchun boshqaruvni yoqing: /control {name} on"
            self.store.set_flag(dev["id"], "screenshot", on)
            return f"«{name}»: ekran rasmi {'YOQILDI (har safar tasdiq so`raladi)' if on else 'o`chirildi'}."
        self.store.set_flag(dev["id"], "allowed", on)
        if not on:
            self.store.cancel_open(dev["id"])
        return (f"«{name}»: boshqaruv {'YOQILDI' if on else 'O`CHIRILDI'}."
                + ("" if not on else " Telefon ilovasida ham «Masofaviy boshqaruv» yoqilgan bo'lishi shart."))

    def status_text(self) -> str:
        devs = self.devices()
        head = f"Masofaviy boshqaruv: {'YOQILGAN' if self.enabled() else 'O`CHIQ'}"
        if not devs:
            return head + "\nTelefon ulanmagan (/pair)."
        lines = [head]
        for i, d in enumerate(devs, 1):
            ctl, caps = self.store.ctl(d["id"]), self.notify.store.caps(d["id"])
            lines.append(f"{i}) {self.label(d)}: server ruxsati {'bor' if ctl['allowed'] else 'yo`q'}, "
                         f"ilovada {'yoqiq' if caps.get('control') else 'o`chiq'}, "
                         f"ekran rasmi {'yoqiq' if ctl['screenshot'] else 'o`chiq'}"
                         f"{'' if caps.get('screenshot') else ' (telefon tayyor emas)' if ctl['screenshot'] else ''}")
        return "\n".join(lines)

    def log_text(self, limit: int = 10) -> str:
        rows = self.store.recent(limit)
        if not rows:
            return "Buyruqlar jurnali bo'sh."
        names = {d["id"]: self.label(d) for d in self.devices()}
        out = []
        for r in rows:
            when = parse(r["created"]).astimezone().strftime("%d.%m %H:%M")
            out.append(f"#{r['id']} {when} {names.get(r['device_id'], '?')}: {r['action']} [{r['source']}] → "
                       f"{r['status']}" + (f" ({r['result']})" if r["result"] else ""))
        return "\n".join(out)

    def tick(self) -> int:
        return self.store.expire()
