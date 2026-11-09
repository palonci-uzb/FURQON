"""/apps va /usage."""
from __future__ import annotations

from .center import AppsError

CMDS = {"/apps", "/usage"}


def handle(bot, chat_id: int, cmd: str, arg: str) -> bool:
    if cmd not in CMDS:
        return False
    a = getattr(bot, "apps", None)
    if a is None:
        bot.reply(chat_id, "Ilovalar moduli ulanmagan.")
        return True
    if cmd == "/usage":
        bot.reply(chat_id, a.usage_text())
        return True
    verb, _, rest = arg.strip().partition(" ")
    verb, rest = verb.lower(), rest.strip()
    if verb == "add":
        parts = rest.rsplit(" ", 1)
        if len(parts) != 2:
            bot.reply(chat_id, "Foydalanish: /apps add Grow Up uz.growup.app  (yoki https://... havola)")
            return True
        try:
            r = a.add(parts[0], parts[1])
        except AppsError as e:
            bot.reply(chat_id, f"Qo'shilmadi: {e}")
            return True
        bot.reply(chat_id, f"✅ «{r['label']}» qo'shildi. Telefon ilovasi keyingi sinxronlashda ko'radi.")
    elif verb in ("del", "rm"):
        bot.reply(chat_id, "O'chirildi." if a.remove(rest) else "Bunday ilova yo'q.")
    elif verb in ("watch", "unwatch"):
        bot.reply(chat_id, ("Kuzatuv yoqildi." if verb == "watch" else "Kuzatuv o'chirildi.") if a.set_watch(rest, verb == "watch")
                  else "Bunday ilova yo'q.")
    else:
        bot.reply(chat_id, a.list_text())
    return True
