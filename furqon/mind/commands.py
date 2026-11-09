"""Telegram buyruqlari: /character /brain /lessons /skill /s /voice."""
from __future__ import annotations

import re

from . import traits as T
from .skills import SkillError, parse_steps

CMDS = {"/character", "/brain", "/lessons", "/skill", "/s", "/voice", "/feedback"}


def handle(bot, chat_id: int, cmd: str, arg: str) -> bool:
    if cmd not in CMDS:
        return False
    m = getattr(bot, "mind", None)
    if m is None:
        bot.reply(chat_id, "Aql moduli ulanmagan.")
        return True
    arg = arg.strip()
    low = arg.lower()
    if cmd == "/character":
        _character(bot, chat_id, m, low)
    elif cmd == "/brain":
        if low.startswith("forget"):
            w = arg[6:].strip()
            ok = bool(w) and m.neurons.forget(w)
            bot.reply(chat_id, f"«{w}» neyroni va bog'lari o'chirildi." if ok else "Bunday neyron topilmadi. /brain")
        else:
            bot.reply(chat_id, m.neurons.text())
    elif cmd == "/lessons":
        _lessons(bot, chat_id, m, low)
    elif cmd == "/skill":
        _skill(bot, chat_id, m, arg)
    elif cmd == "/s":
        run_skill(bot, chat_id, arg.split(" ")[0] if arg else "")
    elif cmd == "/voice":
        _voice(bot, chat_id, m, low)
    elif cmd == "/feedback":
        if low in ("on", "off"):
            m.set_feedback_ui(low == "on")
            bot.reply(chat_id, "👍/👎 tugmalari: " + ("yoqildi" if low == "on" else "o'chirildi. Baribir tuzatsangiz o'rganaman, /lessons da ko'rasiz"))
        else:
            bot.reply(chat_id, f"👍/👎 tugmalari hozir: {'yoqiq' if m.feedback_ui() else 'o`chiq'}. /feedback on yoki off")
    return True


def _character(bot, chat_id, m, low):
    ch = m.character
    if low == "reset":
        ch.reset()
        bot.reply(chat_id, "Xarakter neytral holatga qaytdi (saboqlar saqlandi).")
    elif low in ("auto on", "auto off"):
        ch.set_auto(low.endswith("on"))
        bot.reply(chat_id, "O'z-o'zidan moslashish: " + ("yoqildi" if low.endswith("on") else "o'chirildi"))
    elif low.startswith("unlock"):
        k = low[6:].strip()
        bot.reply(chat_id, f"{k} qulfi ochildi." if ch.unlock(k) else "Bunday sifat yo'q. /character")
    elif low.startswith("set "):
        mm = re.fullmatch(r"set\s+([a-z]+)\s+(\d{1,2})", low)
        if not mm or mm.group(1) not in T.TRAITS or int(mm.group(2)) > 10:
            bot.reply(chat_id, "Foydalanish: /character set brevity 8  (0-10). Sifatlar: " + ", ".join(T.TRAITS))
        else:
            ch.set_value(mm.group(1), int(mm.group(2)) / 10)
            bot.reply(chat_id, f"{mm.group(1)} = {mm.group(2)}/10 🔒 (qulflandi, o'zi o'zgartirmaydi)")
    else:
        bot.reply(chat_id, "🧬 " + ch.summary() + "\n\n/character set <sifat> <0-10> · unlock <sifat> · auto on|off · reset")


def _lessons(bot, chat_id, m, low):
    if low == "clear":
        bot.reply(chat_id, f"{m.character.clear_lessons()} ta saboq o'chirildi.")
    elif low.startswith("del"):
        mm = re.fullmatch(r"del\s+#?(\d{1,9})", low)
        ok = bool(mm) and m.character.delete_lesson(int(mm.group(1)))
        bot.reply(chat_id, "O'chirildi." if ok else "Foydalanish: /lessons del 3")
    else:
        bot.reply(chat_id, m.lessons_text())


def _skill(bot, chat_id, m, arg):
    low = arg.lower()
    if low.startswith("del"):
        n = low[3:].strip().lstrip("/!")
        bot.reply(chat_id, "O'chirildi." if m.skills.delete(n) else "Bunday skill yo'q.")
    elif low.startswith("new"):
        mm = re.fullmatch(r"new\s+(\S+)\s*=\s*(.+)", arg, re.I | re.S)
        if not mm:
            bot.reply(chat_id, "Foydalanish: /skill new tong = /today; /tasks; /goals")
            return
        try:
            name = m.skills.create(mm.group(1), parse_steps(mm.group(2)))
        except SkillError as e:
            bot.reply(chat_id, f"Skill yaratilmadi: {e}")
            return
        bot.reply(chat_id, f"✅ Skill «{name}» tayyor. Ishga tushirish: /s {name}  yoki  !{name}")
    else:
        bot.reply(chat_id, m.skills.text())


def _voice(bot, chat_id, m, low):
    if low.startswith("lang"):
        v = low[4:].strip()
        if m.set_voice_lang(v):
            bot.reply(chat_id, f"Ovoz tili: {v}")
        else:
            bot.reply(chat_id, "Foydalanish: /voice lang uz | en | ru | auto")
        return
    t = m.transcriber
    st = "tayyor ✅ (Groq Whisper)" if t and t.available else "GROQ_API_KEY yo'q ❌"
    bot.reply(chat_id, f"🎤 Ovozli xabar: {st}\nTil: {m.voice_lang()} · max {m.voice_max_s()} s\n"
                       "Ovoz yuborsangiz, matnga aylantirib, oddiy xabardek ishlayman. Javobim matn bo'ladi.\n"
                       "/voice lang uz|en|ru|auto")


_depth = 0


def run_skill(bot, chat_id: int, name: str) -> None:
    """Skill qadamlarini ega nomidan ketma-ket bajaradi. Faqat ALLOWED ro'yxatidagi buyruqlar."""
    global _depth
    m = bot.mind
    name = (name or "").lower().lstrip("/!")
    steps = m.skills.steps(name) if name else None
    if not steps:
        bot.reply(chat_id, "Bunday skill yo'q. /skill")
        return
    if _depth > 0:
        bot.reply(chat_id, "Skill ichida skill ishlamaydi.")
        return
    m.skills.used(name)
    _depth += 1
    try:
        bot.reply(chat_id, f"▶️ {name}: {len(steps)} qadam")
        for st in steps:
            bot.handle_update({"message": {"message_id": 0, "from": {"id": bot.owner_id},
                                           "chat": {"id": chat_id, "type": "private"}, "text": st}})
    finally:
        _depth -= 1
