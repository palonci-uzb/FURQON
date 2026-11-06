"""Notification Center bot buyruqlari: /pair /devices /unpair /remind /reminders /cancel /alarm /alarms /testpush /fallback"""
from __future__ import annotations

from datetime import datetime, timezone

from ..timeparse import describe_repeat, parse_when
from .store import from_iso, iso

UTC = timezone.utc
CMDS = {"/pair", "/devices", "/unpair", "/remind", "/reminders", "/cancel", "/alarm", "/alarms", "/testpush",
        "/fallback"}

CAP_LABELS = {
    "notifications": "bildirishnoma",
    "exact_alarm": "aniq budilnik",
    "battery_unrestricted": "fon rejimi (batareya cheklovsiz)",
    "full_screen": "to'liq ekran budilnik",
}
REQUIRED_CAPS = ("notifications", "exact_alarm", "battery_unrestricted")


def _local(bot, s: str) -> str:
    return from_iso(s).astimezone(bot.cfg.tz).strftime("%d.%m %H:%M")


def handle(bot, chat_id: int, cmd: str, arg: str) -> bool:
    c = getattr(bot, "notify", None)
    if cmd not in CMDS:
        return False
    if c is None:
        bot.reply(chat_id, "Notification Center ulanmagan.")
        return True
    fn = globals()[f"_cmd_{cmd[1:]}"]
    fn(bot, c, chat_id, arg.strip())
    return True


def _cmd_pair(bot, c, chat_id, arg):
    code = c.store.create_pair_code()
    url = c.public_url or "(PUBLIC_URL .env da yozilmagan)"
    bot.reply(chat_id, f"Ilovani ulash kodi: {code}\n10 daqiqa amal qiladi, bir marta ishlatiladi.\n"
                       f"Ilovada: Server manzili: {url}\nKod: {code}")


def _cmd_devices(bot, c, chat_id, arg):
    devs = c.store.list_devices()
    if not devs:
        bot.reply(chat_id, "Ulangan qurilma yo'q. /pair bilan kod oling va ilovaga kiriting.")
        return
    lines = []
    for d in devs:
        caps = c.store.caps(d["id"])
        missing = [CAP_LABELS[k] for k in REQUIRED_CAPS if not caps.get(k)]
        push = "FCM" if d["fcm_token"] else "faqat so'rov (pull)"
        seen = _local(bot, d["last_seen"]) if d["last_seen"] else "yo'q"
        line = f"• {d['name']} [{d['id']}]: {push}, oxirgi aloqa {seen}"
        if d["last_error"]:
            line += f"\n  ⚠ oxirgi xato: {d['last_error']}"
        if missing:
            line += "\n  ⚠ ruxsat yo'q: " + ", ".join(missing)
        lines.append(line)
    if not c.push.configured:
        lines.append("\nFCM sozlanmagan (FCM_SERVICE_ACCOUNT_JSON). Push o'rniga ilova so'rov yuborib turadi.")
    bot.reply(chat_id, "Qurilmalar:\n" + "\n".join(lines))


def _cmd_unpair(bot, c, chat_id, arg):
    if not arg:
        bot.reply(chat_id, "Foydalanish: /unpair <qurilma id>. Ro'yxat: /devices")
    elif c.store.remove_device(arg):
        bot.reply(chat_id, "Qurilma o'chirildi. Uning kaliti endi ishlamaydi.")
    else:
        bot.reply(chat_id, "Bunday qurilma topilmadi.")


def _cmd_remind(bot, c, chat_id, arg):
    now = datetime.now(bot.cfg.tz)
    try:
        p = parse_when(arg, now)
    except ValueError as e:
        bot.reply(chat_id, f"{e}\n\nMisollar:\n/remind 18:00 Dars qilish\n/remind ertaga 9:00 Dentist\n"
                           f"/remind 30 daqiqadan keyin Choy\n/remind har kuni 07:00 Suv ich\n"
                           f"/remind har dushanba va juma 19:00 Sport")
        return
    if not p.rest:
        bot.reply(chat_id, "Nima haqida eslatay? Vaqtdan keyin matn yozing.")
        return
    nid = c.store.add_notification(p.rest, p.due, repeat=p.repeat)
    c.dispatcher.push_sync()
    when = p.due.strftime("%d.%m %H:%M")
    bot.reply(chat_id, f"✅ Eslatma #{nid}: {when} ({describe_repeat(p.repeat)})\n{p.rest}")


def _cmd_reminders(bot, c, chat_id, arg):
    rows = c.store.upcoming()
    if not rows:
        bot.reply(chat_id, "Rejalashtirilgan eslatma yo'q.")
        return
    bot.reply(chat_id, "Eslatmalar:\n" + "\n".join(
        f"#{r['id']} {_local(bot, r['due_at'])} {('(' + describe_repeat(r['repeat']) + ') ') if r['repeat'] else ''}{r['title']}"
        for r in rows))


def _cmd_cancel(bot, c, chat_id, arg):
    if not arg.isdigit():
        bot.reply(chat_id, "Foydalanish: /cancel <eslatma raqami>")
        return
    n = c.store.get_notification(int(arg))
    if n and c.store.cancel(int(arg)):
        # takrorlanuvchi bo'lsa, keyingi nusxalar ham bekor qilinadi
        if n["repeat"]:
            c.store.db.execute("UPDATE notifications SET status='cancelled' WHERE status='scheduled' "
                               "AND title=? AND repeat=?", (n["title"], n["repeat"]))
        c.dispatcher.push_sync()
        bot.reply(chat_id, "Bekor qilindi" + (" (takrorlanishi ham)." if n["repeat"] else "."))
    else:
        bot.reply(chat_id, "Bunday faol eslatma topilmadi.")


def _cmd_alarm(bot, c, chat_id, arg):
    parts = arg.split(None, 1)
    if parts and parts[0].lower() in ("del", "off", "on") and len(parts) == 2 and parts[1].strip().isdigit():
        action, aid = parts[0].lower(), int(parts[1])
        if action == "del":
            ok = c.store.delete_alarm(aid)
        else:
            ok = c.store.set_alarm_enabled(aid, action == "on", datetime.now(bot.cfg.tz))
        if ok:
            c.dispatcher.push_sync()
        bot.reply(chat_id, "Bajarildi." if ok else "Bunday budilnik yo'q.")
        return
    now = datetime.now(bot.cfg.tz)
    try:
        p = parse_when(arg, now)
    except ValueError as e:
        bot.reply(chat_id, f"{e}\n\nMisollar:\n/alarm 06:30\n/alarm ish kunlari 06:30 Uyg'on\n"
                           f"/alarm har kuni 05:00 Bomdod\n/alarm off 3  /alarm on 3  /alarm del 3")
        return
    aid = c.store.add_alarm(p.due.hour, p.due.minute, p.repeat, p.rest, p.due)
    c.dispatcher.push_sync()
    bot.reply(chat_id, f"⏰ Budilnik #{aid}: {p.due.strftime('%H:%M')} ({describe_repeat(p.repeat)}) {p.rest}\n"
                       f"Ilova sinxronlanganda telefonning o'zida o'rnatiladi.")


def _cmd_alarms(bot, c, chat_id, arg):
    rows = c.store.list_alarms()
    if not rows:
        bot.reply(chat_id, "Budilnik yo'q. /alarm 06:30")
        return
    bot.reply(chat_id, "Budilniklar:\n" + "\n".join(
        f"#{a['id']} {a['hh']:02d}:{a['mm']:02d} ({describe_repeat(a['repeat'])}) "
        f"{'🟢' if a['enabled'] else '⚪'} {a['label']}" for a in rows))


def _cmd_testpush(bot, c, chat_id, arg):
    now = datetime.now(UTC)
    nid = c.store.add_notification("FURQON sinov bildirishnomasi", now, "Agar buni ko'rsangiz, tizim ishlayapti.",
                                   kind="info", priority="high", source="test")
    stats = c.dispatcher.tick(now)
    n = c.store.get_notification(nid)
    lines = [f"Holat: {n['status']}"]
    for d in c.store.deliveries_for(nid):
        who = d["device_id"] or "Telegram"
        lines.append(f"• {who} [{d['channel']}] {d['status']} {d['error']}".strip())
    if n["last_error"]:
        lines.append(f"Xato: {n['last_error']}")
    bot.reply(chat_id, "\n".join(lines))


def _cmd_fallback(bot, c, chat_id, arg):
    if arg.lower() in ("on", "off"):
        c.store.db.set_setting("tg_fallback", "1" if arg.lower() == "on" else "0")
        bot.reply(chat_id, f"Telegram zaxira: {arg.lower()}")
    else:
        cur = "on" if c.dispatcher.tg_fallback() else "off"
        bot.reply(chat_id, f"Telegram zaxira hozir: {cur}. /fallback on yoki /fallback off\n"
                           f"(Ilovaga yetkazib bo'lmasa yoki tasdiqlanmasa, Telegramga xabar keladi.)")
