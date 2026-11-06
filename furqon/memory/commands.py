"""Xotira buyruqlari: /memory /vocab /addword /forgetword /known /review /skip /stop /results /mistakes
/facts /remember /forgetfact /process /aios /suggest"""
from __future__ import annotations

import json

from ..telegram_api import TelegramError
from .textparse import has_secret, parse_vocab_lines

CMDS = {"/memory", "/vocab", "/addword", "/forgetword", "/known", "/review", "/skip", "/stop", "/results",
        "/mistakes", "/facts", "/remember", "/forgetfact", "/process", "/aios", "/suggest"}


def handle(bot, chat_id: int, cmd: str, arg: str) -> bool:
    if cmd not in CMDS:
        return False
    m = getattr(bot, "memory", None)
    if m is None:
        bot.reply(chat_id, "Xotira moduli ulanmagan.")
        return True
    globals()[f"_cmd_{cmd[1:]}"](bot, m, chat_id, arg.strip())
    return True


def _score(r) -> str:
    sc = ""
    if r["score"] is not None:
        sc = f"{r['score']:g}" + (f"/{r['max_score']:g}" if r["max_score"] else "")
    bd = f"Band {r['band']:g}" if r["band"] is not None else ""
    return " ".join(x for x in (r["exam"], r["section"], sc, bd) if x)


def _cmd_memory(bot, m, chat_id, arg):
    c = m.store.counts()
    lines = [f"🧠 Xotira: {c['total']} so'z ({c['learning']} yodlanmoqda, {c['known']} yodlangan), "
             f"{c['facts']} fakt, {c['results']} natija, {c['mistakes']} xato.",
             f"Takrorlashga tayyor: {len(m.store.due_vocab(limit=50))} ta so'z (/review)",
             f"Almashtirish tavsiyalari: {'yoqilgan' if m.suggestions_on() else 'o`chirilgan'} (/suggest on|off)"]
    new = bot.db.inbox_counts()["new"]
    if new:
        lines.append(f"Hali tahlil qilinmagan: {new} ta element (/process)")
    if not m.ai_ready():
        lines.append("AI ulanmagan: so'zlar ro'yxatini ayirish ishlaydi, lekin natija/xato/fakt ajratish uchun AI kalit kerak.")
    bot.reply(chat_id, "\n".join(lines))


def _cmd_vocab(bot, m, chat_id, arg):
    status = arg.lower() if arg.lower() in ("learning", "known") else None
    topic = arg if arg and not status else None
    rows = m.store.list_vocab(status, 40, topic)
    c = m.store.vocab_counts()
    if not rows:
        bot.reply(chat_id, "Lug'at bo'sh. So'zlar ro'yxatini yuboring yoki /addword word - ma'no")
        return
    lines = [f"Lug'at: {c['total']} ta ({c['learning']} yodlanmoqda, {c['known']} yodlangan). Oxirgilari:"]
    for r in rows:
        mark = "🎓" if r["status"] == "known" else "📖"
        lines.append(f"{mark} {r['word']}" + (f" ({r['pos']})" if r["pos"] else "") +
                     (f": {r['meaning']}" if r["meaning"] else ""))
    bot.reply(chat_id, "\n".join(lines))


def _cmd_addword(bot, m, chat_id, arg):
    pairs = parse_vocab_lines(arg)
    if not pairs:
        bot.reply(chat_id, "Foydalanish: /addword crucial - muhim\n(ko'p qator bo'lsa, ro'yxatni oddiy xabar qilib yuboring)")
        return
    new = 0
    for p in pairs:
        _, n = m.store.add_vocab(p["word"], p["meaning"], pos=p["pos"])
        new += n
    m.export()
    bot.reply(chat_id, f"Qo'shildi: {new} ta yangi so'z" + (f", {len(pairs) - new} tasi avvaldan bor edi" if new < len(pairs) else "") + ".")


def _cmd_forgetword(bot, m, chat_id, arg):
    if not arg:
        bot.reply(chat_id, "Foydalanish: /forgetword crucial")
    elif m.store.delete_vocab(arg):
        m.export()
        bot.reply(chat_id, "O'chirildi.")
    else:
        bot.reply(chat_id, "Bunday so'z lug'atda yo'q.")


def _cmd_known(bot, m, chat_id, arg):
    if not arg:
        bot.reply(chat_id, "Foydalanish: /known crucial (yodlangan deb belgilash)")
    else:
        bot.reply(chat_id, "Yodlangan deb belgilandi 🎓" if m.store.mark_known(arg) else "Bunday so'z yo'q.")


def _cmd_review(bot, m, chat_id, arg):
    bot.reply(chat_id, m.review.start())


def _cmd_skip(bot, m, chat_id, arg):
    if m.review.active():
        bot.reply(chat_id, m.review.answer("", skip=True))
    else:
        bot.reply(chat_id, "Faol takrorlash yo'q. /review")


def _cmd_stop(bot, m, chat_id, arg):
    bot.reply(chat_id, m.review.stop())


def _cmd_results(bot, m, chat_id, arg):
    rows = m.store.list_results(10)
    if not rows:
        bot.reply(chat_id, "Natijalar yo'q. Test natijasi rasmini yoki matnini yuboring.")
        return
    bot.reply(chat_id, "Natijalar (yangidan eskiga):\n" + "\n".join(
        f"• {_score(r)}" + (f" ({r['taken_on']})" if r["taken_on"] else "") for r in rows))


def _cmd_mistakes(bot, m, chat_id, arg):
    rows = m.store.list_mistakes(15)
    if not rows:
        bot.reply(chat_id, "Saqlangan xato yo'q.")
        return
    bot.reply(chat_id, "Xatolar (ko'p takrorlanganlari birinchi):\n" + "\n".join(
        f"• [{r['category']}] {r['times']}x " + (f"{r['wrong']} → {r['right']}" if r["wrong"] else r["note"])
        for r in rows))


def _cmd_facts(bot, m, chat_id, arg):
    rows = m.store.list_facts(30)
    if not rows:
        bot.reply(chat_id, "Saqlangan fakt yo'q. /remember <matn> bilan qo'shing.")
        return
    bot.reply(chat_id, "Men siz haqingizda bilganlarim:\n" + "\n".join(
        f"#{r['id']} [{r['kind']}] {r['text']}" for r in rows) + "\n\nXato bo'lsa: /forgetfact <raqam>")


def _cmd_remember(bot, m, chat_id, arg):
    if not arg:
        bot.reply(chat_id, "Foydalanish: /remember Ertalab 5 da turishni xohlayman")
    elif has_secret(arg):
        bot.reply(chat_id, "Bunda parol/token/karta raqamiga o'xshash narsa bor. Bunday ma'lumotni saqlamayman.")
    else:
        fid = m.store.add_fact(arg, "note", 4, manual=True)
        bot.reply(chat_id, f"Eslab qoldim (#{fid})." if fid else "Bu allaqachon xotirada.")


def _cmd_forgetfact(bot, m, chat_id, arg):
    if arg.isdigit() and m.store.delete_fact(int(arg)):
        bot.reply(chat_id, "O'chirildi.")
    else:
        bot.reply(chat_id, "Foydalanish: /forgetfact <raqam> (ro'yxat: /facts)")


def _cmd_process(bot, m, chat_id, arg):
    st = m.process_pending()
    if st.get("busy"):
        bot.reply(chat_id, "Tahlil allaqachon ketmoqda, birozdan keyin qayta urinib ko'ring.")
        return
    left = bot.db.inbox_counts()["new"]
    bot.reply(chat_id, f"Tahlil: {st['items']} element, +{st['vocab']} so'z, +{st['results']} natija, "
                       f"+{st['mistakes']} xato, +{st['facts']} fakt. Qolgan: {left}."
              + ("" if m.ai_ready() else "\nAI kaliti yo'q: faqat lug'at ro'yxatlari ajratildi."))


def _cmd_aios(bot, m, chat_id, arg):
    files = m.export()
    if not files:
        bot.reply(chat_id, "Eksport yozilmadi (jurnalga qarang).")
        return
    c = m.store.vocab_counts()
    if not c["total"]:
        bot.reply(chat_id, "Lug'at bo'sh, eksport qilinadigan narsa yo'q.")
        return
    bot.reply(chat_id, f"AIOS uchun {c['total']} ta so'z tayyorlandi. Fayllarni yuboryapman "
                       f"(papka: {m.export_dir}).")
    for key in ("json", "csv", "md"):
        try:
            bot.api.send_document(chat_id, files[key].name, files[key].read_bytes(), "FURQON lug'ati")
        except (TelegramError, AttributeError) as e:
            bot.reply(chat_id, f"{files[key].name} yuborilmadi: {e}")


def _cmd_suggest(bot, m, chat_id, arg):
    v = arg.lower()
    if v in ("on", "off"):
        bot.db.set_setting("suggest", "1" if v == "on" else "0")
        bot.reply(chat_id, f"Almashtirish tavsiyalari: {v}")
    else:
        bot.reply(chat_id, f"Hozir: {'on' if m.suggestions_on() else 'off'}. /suggest on yoki /suggest off\n"
                           f"(Oddiy so'z yozsangiz va yodlayotgan so'zingiz mos kelsa, taklif beraman.)")
