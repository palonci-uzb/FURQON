"""Ko'prik buyruqlari: /connectors /sync /task /tasks /taskdone /aiosinfo /aioscat"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

CMDS = {"/connectors", "/sync", "/task", "/tasks", "/taskdone", "/aiosinfo", "/aioscat", "/mirror", "/hisobot", "/natija"}

TASK_HELP = ("Misollar:\n/task 21:00 Ingliz tilini takrorlash\n/task ertaga 09:30 Sport 45 daqiqa\n"
             "/task 2026-12-01 IELTS mock")


def parse_task(arg: str, today: datetime) -> dict | None:
    """'ertaga 09:30 Sport 45 daqiqa' -> {title, date, start_time, duration_min}. Sarlavha bo'sh bo'lsa None."""
    s = " " + arg.strip() + " "
    date = None
    m = re.search(r"\s(\d{4}-\d{2}-\d{2})\s", s)
    if m:
        date = m.group(1)
        s = s.replace(m.group(0), " ", 1)
    else:
        for word, delta in (("ertaga", 1), ("bugun", 0), ("indinga", 2)):
            m = re.search(rf"\s{word}\s", s, re.I)
            if m:
                date = (today + timedelta(days=delta)).date().isoformat()
                s = s.replace(m.group(0), " ", 1)
                break
    st = None
    m = re.search(r"\s([01]?\d|2[0-3]):([0-5]\d)\s", s)
    if m:
        st = f"{int(m.group(1)):02d}:{m.group(2)}"
        s = s.replace(m.group(0), " ", 1)
    dur = None
    m = re.search(r"\s(\d{1,3})\s*(?:daqiqa|daq|min|m)\s", s, re.I)
    if m:
        dur = max(1, min(int(m.group(1)), 600))
        s = s.replace(m.group(0), " ", 1)
    title = " ".join(s.split())[:80]
    if not title:
        return None
    return {"title": title, "date": date, "start_time": st, "duration_min": dur}


def handle(bot, chat_id: int, cmd: str, arg: str) -> bool:
    if cmd not in CMDS:
        return False
    cc = getattr(bot, "connectors", None)
    if cc is None:
        bot.reply(chat_id, "Ulagichlar moduli ulanmagan.")
        return True
    arg = arg.strip()
    if cmd == "/connectors":
        parts = arg.split()
        if parts[:1] == ["retry"]:
            n = cc.outbox.retry_dead()
            bot.reply(chat_id, f"{n} ta muvaffaqiyatsiz yozuv qayta navbatga qo'yildi.")
        else:
            bot.reply(chat_id, cc.status_text(live=True))
    elif cmd == "/sync":
        parts = arg.lower().split()
        if len(parts) == 2 and parts[1] in ("on", "off") and parts[0] in cc.connectors:
            cc.set_sync(parts[0], parts[1] == "on")
            bot.reply(chat_id, f"{parts[0]} sinxroni {'yoqildi' if parts[1] == 'on' else 'o`chirildi'}.")
        elif parts[:1] == ["now"] or not parts:
            st = cc.tick()
            bot.reply(chat_id, "Sinxron: " + (", ".join(f"{k}={v}" for k, v in st.items()) if st else "ulangan ilova yo'q"))
        else:
            bot.reply(chat_id, "Foydalanish: /sync now | /sync aios on | /sync aios off")
    elif cmd == "/task":
        t = parse_task(arg, datetime.now(bot.cfg.tz)) if arg else None
        if not t:
            bot.reply(chat_id, TASK_HELP)
        else:
            bot.reply(chat_id, cc.add_task(t["title"], t["date"], t["start_time"], t["duration_min"]))
    elif cmd == "/tasks":
        bot.reply(chat_id, cc.tasks_text(arg if re.fullmatch(r"\d{4}-\d{2}-\d{2}", arg) else None))
    elif cmd == "/taskdone":
        m = re.fullmatch(r"#?(\d{1,9})", arg)
        bot.reply(chat_id, cc.complete_task(int(m.group(1))) if m else "Foydalanish: /taskdone 12  (raqam /tasks da ko'rinadi)")
    elif cmd == "/aiosinfo":
        bot.reply(chat_id, cc.aios_text())
    elif cmd == "/mirror":
        if arg.lower() == "now":
            res = {k: v for k, v in cc.mirror.pull_all(force=True).items()}
            bot.reply(chat_id, "Zaxira olindi: " + (", ".join(f"{k}={'ok' if v else 'xato'}" for k, v in res.items()) or "ulangan ilova yo'q"))
        else:
            bot.reply(chat_id, cc.mirror.status_text(live=False) + "\n/mirror now - hozir yangilash")
    elif cmd == "/hisobot":
        bot.reply(chat_id, cc.mirror.discipline_report(int(arg) if arg.isdigit() else 7))
    elif cmd == "/natija":
        m = re.fullmatch(r"(?i)(reading|listening|writing|speaking|full)\s+(\d+(?:[.,]\d+)?)(?:\s+(\d(?:[.,]\d+)?))?(?:\s+(.*))?", arg)
        if not arg:
            bot.reply(chat_id, cc.mirror.results_text() + "\n\nYozish: /natija Listening 31 7.0")
        elif not m:
            bot.reply(chat_id, "Foydalanish: /natija Listening 31 7.0  (ball, band, izoh ixtiyoriy)")
        else:
            band = float(m.group(3).replace(",", ".")) if m.group(3) else None
            bot.reply(chat_id, cc.mirror.add_result(m.group(1), float(m.group(2).replace(",", ".")), band, m.group(4) or ""))
    elif cmd == "/aioscat":
        if arg:
            cc.db.set_setting("aios_category", arg[:40])
            bot.reply(chat_id, f"AIOS kategoriyasi: «{arg[:40]}». Yangi so'zlar shu nom ostida qo'shiladi.")
        else:
            bot.reply(chat_id, f"Hozirgi AIOS kategoriyasi: «{cc.category()}». O'zgartirish: /aioscat Nom")
    return True
