"""Telegram buyruqlari: /phone /control /devname /phonelog /yes /no  + oddiy gaplar (intent)."""
from __future__ import annotations

import re

from . import actions as A
from .intent import parse_intent

CMDS = {"/phone", "/control", "/devname", "/phonelog", "/yes", "/no"}

HELP = ("Telefonni boshqarish (avval /control on, so'ng /control <telefon> on):\n"
        "/phone open YouTube\n/phone maps Chilonzor metro\n/phone url https://example.com\n"
        "/phone status\n/phone msg Dori ichish vaqti\n/phone home · /phone back\n/phone screenshot\n"
        "Ikkinchi telefonda: /phone 2 open Telegram   (yoki alias: /devname 2 Ofis)\n"
        "Oddiy gap ham bo'ladi: «Maps ni och», «ikkinchi telefonda YouTube ochib ber» (tasdiq so'raladi)\n"
        "Boshqaruv: /control, /control on|off, /control <telefon> on|off, /control <telefon> screenshot on|off\n"
        "Jurnal: /phonelog")


def _split_device(arg: str, control) -> tuple[str, str]:
    """'2 open X' -> ('2', 'open X'). Birinchi so'z amal bo'lmasa va telefon nomi/raqami bo'lsa, ajratadi."""
    head, _, rest = arg.partition(" ")
    verbs = {"open", "och", "maps", "url", "status", "msg", "home", "back", "screenshot", "skrinshot"}
    if head.lower() in verbs or not rest:
        return "", arg
    return head, rest


def parse_phone_args(arg: str, control) -> tuple[str, str, dict] | str:
    """(hint, action, params) yoki xato matni."""
    arg = arg.strip()
    if not arg:
        return HELP
    hint, rest = _split_device(arg, control)
    verb, _, val = rest.partition(" ")
    verb, val = verb.lower(), val.strip()
    if verb in ("open", "och"):
        return hint, "open_app", {"app": val}
    if verb == "maps":
        m = re.fullmatch(r"(-?\d+(?:\.\d+)?)[ ,]+(-?\d+(?:\.\d+)?)", val)
        return hint, "open_maps", ({"lat": m.group(1), "lng": m.group(2)} if m else {"query": val})
    if verb == "url":
        return hint, "open_url", {"url": val}
    if verb == "msg":
        return hint, "show_message", {"text": val}
    if verb in ("status", "home", "back"):
        return hint, verb, {}
    if verb in ("screenshot", "skrinshot"):
        return hint, "screenshot", {}
    return HELP


def handle(bot, chat_id: int, cmd: str, arg: str) -> bool:
    if cmd not in CMDS:
        return False
    cc = getattr(bot, "control", None)
    if cc is None:
        bot.reply(chat_id, "Qurilma boshqaruvi moduli ulanmagan.")
        return True
    arg = arg.strip()
    if cmd == "/phone":
        r = parse_phone_args(arg, cc)
        if isinstance(r, str):
            bot.reply(chat_id, r)
        else:
            hint, action, params = r
            bot.reply(chat_id, cc.submit(action, params, hint, "slash"))
    elif cmd == "/phonelog":
        bot.reply(chat_id, cc.log_text())
    elif cmd in ("/yes", "/no"):
        m = re.fullmatch(r"#?(\d{1,9})", arg)
        bot.reply(chat_id, cc.confirm(int(m.group(1)), cmd == "/yes") if m else f"Foydalanish: {cmd} 12")
    elif cmd == "/devname":
        hint, _, alias = arg.partition(" ")
        dev, err = cc.resolve(hint)
        if not hint or not alias.strip():
            bot.reply(chat_id, "Foydalanish: /devname 2 Ofis")
        elif dev is None:
            bot.reply(chat_id, err)
        else:
            cc.store.set_alias(dev["id"], alias.strip())
            bot.reply(chat_id, f"Telefon nomi: «{alias.strip()[:30]}»")
    elif cmd == "/control":
        parts = arg.split()
        low = [p.lower() for p in parts]
        if not parts:
            bot.reply(chat_id, cc.status_text() + "\n\n" + HELP)
        elif low in (["on"], ["off"]):
            bot.reply(chat_id, cc.set_enabled(low[0] == "on"))
        elif len(parts) >= 2 and low[-1] in ("on", "off"):
            if len(parts) >= 3 and low[-2] in ("screenshot", "skrinshot"):
                bot.reply(chat_id, cc.set_flags(" ".join(parts[:-2]), "screenshot", low[-1] == "on"))
            else:
                bot.reply(chat_id, cc.set_flags(" ".join(parts[:-1]), "allowed", low[-1] == "on"))
        elif low[0] == "main" and len(parts) >= 2:
            dev, err = cc.resolve(" ".join(parts[1:]))
            if dev is None:
                bot.reply(chat_id, err)
            else:
                cc.db.set_setting("control_main", dev["id"])
                bot.reply(chat_id, f"Asosiy telefon: «{cc.label(dev)}»")
        else:
            bot.reply(chat_id, HELP)
    return True


def try_intent(bot, chat_id: int, text: str) -> bool:
    from .. import docs
    kind = docs.detect_kind(text)
    if kind and getattr(bot, "router", None) is not None:
        url, msg = docs.make(bot.cfg.db_path.parent / "files", bot.router, kind, text)
        bot.reply(chat_id, f"{msg}\n{url}" if url else msg)
        return True
    """Oddiy gapdan buyruq. Boshqaruv yoqilmagan bo'lsa False qaytaradi (xabar AI'ga ketadi). Doim tasdiq so'raydi."""
    cc = getattr(bot, "control", None)
    if cc is not None:
        from . import agent
        if agent.wants_phone(text) and agent.trusted_devices(cc):
            m = __import__("re").search(r"\b(birinchi|ikkinchi|uchinchi|asosiy|eski|yangi)\s+(?:telefon|planshet)", text, __import__("re").I)
            hint = {"birinchi": "1", "ikkinchi": "2", "uchinchi": "3"}.get(m.group(1).lower(), m.group(1).lower()) if m else ""
            bot.reply(chat_id, agent.run_goal(bot, text, hint))
            return True
    if cc is None or not cc.enabled():
        return False
    it = parse_intent(text)
    if it is None:
        return False
    bot.reply(chat_id, cc.submit(it["action"], it["params"], it["device"], "nl", confirm=True))
    return True
