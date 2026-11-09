"""/kun: kun rejasi (ko'rish, boshladim/tugadim, rasm/matndan reja)."""
from __future__ import annotations

CMDS = {"/kun"}


def handle(bot, chat_id: int, cmd: str, arg: str) -> bool:
    if cmd not in CMDS:
        return False
    p = getattr(bot, "plan", None)
    if p is None:
        bot.reply(chat_id, "Reja moduli ulanmagan.")
        return True
    verb, _, rest = arg.strip().partition(" ")
    verb, rest = verb.lower(), rest.strip()
    if verb in ("boshla", "start", "boshladim"):
        bot.reply(chat_id, p.start(rest or None))
    elif verb in ("tugadi", "tugat", "tugatdim", "done"):
        bot.reply(chat_id, p.finish(rest or None))
    elif verb in ("skip", "otkaz", "o'tkaz"):
        bot.reply(chat_id, p.skip(rest or None))
    elif verb == "reja":
        r = p.from_text(rest) if rest else None
        bot.reply(chat_id, r or "Reja matnini ham yozing: /kun reja <matn>. Yoki daftar rasmini yuboring.")
    elif verb == "sync":
        bot.reply(chat_id, p.push(p.today()))
    elif verb == "bekor":
        p.clear_draft()
        bot.reply(chat_id, "Qoralama bekor qilindi.")
    elif verb == "tozala":
        bot.reply(chat_id, p.clear_today())
    else:
        bot.reply(chat_id, p.text() + "\n\n/kun boshla [nom] · /kun tugadi [nom] · /kun skip nom · /kun reja <matn> · /kun sync")
    return True
