"""Life buyruqlari: /log /undo /mood /sleep /energy /today /week /habit /habits /goal /goals /plan /strategy
/checkin /briefing /target"""
from __future__ import annotations

import re
from datetime import date, timedelta

from .analyst import goal_current
from .center import parse_hhmm, parse_weekly
from .parse import LABEL, norm_text, parse_log

CMDS = {"/log", "/undo", "/mood", "/sleep", "/energy", "/today", "/week", "/habit", "/habits", "/goal", "/goals",
        "/plan", "/strategy", "/checkin", "/briefing", "/target"}

LOG_HELP = ("Misollar:\n/log 7 soat uxladim\n/log ingliz 90 daqiqa o'qidim\n/log kecha 45 daqiqa sport qildim\n"
            "/log kayfiyat 4, energiya 3\n/log 2 litr suv\n"
            "(oddiy xabar sifatida yozsangiz ham tushunaman: «7 soat uxladim»)")


def handle(bot, chat_id: int, cmd: str, arg: str) -> bool:
    if cmd not in CMDS:
        return False
    life = getattr(bot, "life", None)
    if life is None:
        bot.reply(chat_id, "Life Tracker moduli ulanmagan.")
        return True
    globals()[f"_cmd_{cmd[1:]}"](bot, life, chat_id, arg.strip())
    return True


def parse_deadline(s: str, today: date) -> str | None:
    s = s.strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    try:
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?", s)
        if m:
            y = int(m.group(3)) if m.group(3) else today.year
            d = date(y, int(m.group(2)), int(m.group(1)))
            if not m.group(3) and d < today:
                d = date(y + 1, d.month, d.day)
            return d.isoformat()
        m = re.fullmatch(r"(\d{1,3})\s*kun(?:dan keyin)?", s.lower())
        if m:
            return (today + timedelta(days=int(m.group(1)))).isoformat()
    except ValueError:
        return None
    return None


# ---------- yozuvlar ----------
def _cmd_log(bot, life, chat_id, arg):
    if not arg:
        bot.reply(chat_id, LOG_HELP)
        return
    res = life.autolog(arg)
    bot.reply(chat_id, res.text or ("Tushunmadim.\n" + LOG_HELP))


def _quick(bot, life, chat_id, arg, template: str, usage: str):
    if not arg:
        bot.reply(chat_id, usage)
        return
    res = life.autolog(template.format(arg))
    bot.reply(chat_id, res.text or usage)


def _cmd_mood(bot, life, chat_id, arg):
    _quick(bot, life, chat_id, arg, "kayfiyat {}", "Foydalanish: /mood 4 (1 dan 5 gacha)")


def _cmd_energy(bot, life, chat_id, arg):
    _quick(bot, life, chat_id, arg, "energiya {}", "Foydalanish: /energy 3 (1 dan 5 gacha)")


def _cmd_sleep(bot, life, chat_id, arg):
    _quick(bot, life, chat_id, arg, "{} soat uxladim", "Foydalanish: /sleep 7 yoki /sleep 6.5")


def _cmd_undo(bot, life, chat_id, arg):
    e = life.store.last_entry()
    if not e:
        bot.reply(chat_id, "O'chiradigan yozuv yo'q.")
        return
    life.store.delete_entry(e["id"])
    bot.reply(chat_id, f"O'chirildi: {LABEL.get(e['kind'], e['kind'])} {e['value']:g} ({e['day']})")


def _cmd_today(bot, life, chat_id, arg):
    bot.reply(chat_id, life.today_text())


def _cmd_week(bot, life, chat_id, arg):
    days = int(arg) if arg.isdigit() else 7
    bot.reply(chat_id, life.report_text(max(3, min(days, 90))))


# ---------- odatlar ----------
def _habit_line(life, h, today) -> str:
    st = life.store.streak(h["id"], today)
    done = "✅" if life.store.is_done(h["id"], today) else "⬜"
    wk = life.store.week_count(h["id"], today)
    return f"{done} #{h['id']} {h['name']}  hafta: {wk}/{h['per_week']}" + (f"  🔥{st}" if st >= 2 else "")


def _cmd_habits(bot, life, chat_id, arg):
    _cmd_habit(bot, life, chat_id, "list")


def _cmd_habit(bot, life, chat_id, arg):
    today = life.now().date()
    sub, _, rest = arg.partition(" ")
    sub, rest = sub.lower(), rest.strip()
    st = life.store
    if sub in ("", "list"):
        hs = st.list_habits()
        if not hs:
            bot.reply(chat_id, "Odat yo'q. Qo'shish: /habit add Ingliz tili 7  (oxirgi raqam: haftasiga necha marta)")
            return
        bot.reply(chat_id, "Odatlar:\n" + "\n".join(_habit_line(life, h, today) for h in hs))
    elif sub == "add":
        m = re.match(r"(.+?)(?:\s+(\d))?$", rest)
        if not rest or not m:
            bot.reply(chat_id, "Foydalanish: /habit add Ingliz tili 7")
            return
        per = int(m.group(2)) if m.group(2) else 7
        hid, new = st.add_habit(m.group(1), per, today)
        bot.reply(chat_id, f"{'Qo`shildi' if new else 'Yangilandi'}: #{hid} haftasiga {max(1, min(7, per))} marta.")
    elif sub in ("done", "did"):
        day = today
        if rest.lower().endswith(" kecha"):
            day, rest = today - timedelta(days=1), rest[:-6].strip()
        h = st.find_habit(rest)
        if not h:
            bot.reply(chat_id, "Bunday odat topilmadi. /habit list")
        elif st.mark_done(h["id"], day):
            bot.reply(chat_id, f"✅ {h['name']}: bajarildi. Seriya: {st.streak(h['id'], today)} kun")
        else:
            bot.reply(chat_id, "Bu allaqachon belgilangan.")
    elif sub == "undo":
        h = st.find_habit(rest)
        bot.reply(chat_id, "Bekor qilindi." if h and st.undo_done(h["id"], today) else "Bugun belgilanmagan yoki topilmadi.")
    elif sub in ("del", "delete", "remove"):
        bot.reply(chat_id, "Odat o'chirildi (tarixi saqlanadi)." if st.remove_habit(rest) else "Topilmadi.")
    else:
        bot.reply(chat_id, "/habit list | add <nom> [haftasiga] | done <nom> [kecha] | undo <nom> | del <nom>")


# ---------- maqsadlar ----------
def _cmd_goals(bot, life, chat_id, arg):
    _cmd_goal(bot, life, chat_id, "list")


def _cmd_goal(bot, life, chat_id, arg):
    today = life.now().date()
    sub, _, rest = arg.partition(" ")
    sub, rest = sub.lower(), rest.strip()
    st = life.store
    if sub in ("", "list"):
        txt = life.goals_text()
        bot.reply(chat_id, ("Maqsadlar:\n" + txt) if txt else
                  "Maqsad yo'q. Qo'shish: /goal add IELTS Listening 9.0 | 2026-12-20")
    elif sub == "add":
        title, _, dl = rest.partition("|")
        title = title.strip()
        if not title:
            bot.reply(chat_id, "Foydalanish: /goal add IELTS Listening 9.0 | 20.12")
            return
        deadline = ""
        if dl.strip():
            deadline = parse_deadline(dl, today) or ""
            if not deadline:
                bot.reply(chat_id, "Muddat tushunarsiz. Misol: 2026-12-20, 20.12 yoki 45 kun")
                return
        nums = re.findall(r"\d+(?:[.,]\d+)?", title)
        target = float(nums[-1].replace(",", ".")) if nums else None
        kind = "ielts" if "ielts" in title.lower() else "other"
        unit = "band" if kind == "ielts" else ""
        gid = st.add_goal(title, target=target, unit=unit, deadline=deadline, kind=kind)
        bot.reply(chat_id, f"🎯 Maqsad #{gid} qo'shildi: {title}"
                           + (f" (muddat {deadline})" if deadline else ""))
    elif sub in ("set", "progress"):
        m = re.match(r"#?(\d+)\s+(\d+(?:[.,]\d+)?)$", rest)
        if not m:
            bot.reply(chat_id, "Foydalanish: /goal set 1 7.5")
        else:
            ok = st.set_goal_current(int(m.group(1)), float(m.group(2).replace(",", ".")))
            bot.reply(chat_id, "Yangilandi." if ok else "Bunday maqsad yo'q.")
    elif sub in ("done", "drop"):
        gid = rest.lstrip("#")
        if gid.isdigit() and st.set_goal_status(int(gid), "done" if sub == "done" else "dropped"):
            bot.reply(chat_id, "Barakalla, maqsad bajarildi! 🎉" if sub == "done" else "Maqsad bekor qilindi.")
        else:
            bot.reply(chat_id, "Foydalanish: /goal done <raqam>")
    else:
        bot.reply(chat_id, "/goal list | add <matn> [| muddat] | set <id> <qiymat> | done <id> | drop <id>")


# ---------- reja va tahlil ----------
def _cmd_plan(bot, life, chat_id, arg):
    if life.memory and life.memory.ai_ready():
        bot.api.send_chat_action(chat_id, "typing")
    bot.reply(chat_id, life.plan_text(with_ai=arg.lower() != "tez"))


def _cmd_strategy(bot, life, chat_id, arg):
    if life.memory and life.memory.ai_ready():
        bot.api.send_chat_action(chat_id, "typing")
    bot.reply(chat_id, life.strategy_text())


def _cmd_checkin(bot, life, chat_id, arg):
    bot.reply(chat_id, life.checkin_text())


def _cmd_target(bot, life, chat_id, arg):
    m = re.match(r"study\s+(\d{1,3})$", arg.lower())
    if not m or not 5 <= int(m.group(1)) <= 600:
        bot.reply(chat_id, f"Kunlik o'qish maqsadi hozir {life.study_target()} daqiqa. O'zgartirish: /target study 90")
        return
    bot.db.set_setting("study_target", m.group(1))
    bot.reply(chat_id, f"Kunlik o'qish maqsadi: {m.group(1)} daqiqa.")


def _cmd_briefing(bot, life, chat_id, arg):
    parts = arg.lower().split()
    db = bot.db
    if parts[:1] == ["on"]:
        db.set_setting("brief_on", "1")
    elif parts[:1] == ["off"]:
        db.set_setting("brief_on", "0")
    elif len(parts) == 2 and parts[0] in ("morning", "evening"):
        if not parse_hhmm(parts[1]):
            bot.reply(chat_id, "Vaqt shakli: 07:00")
            return
        db.set_setting(f"brief_{parts[0]}", parts[1])
    elif len(parts) == 3 and parts[0] == "weekly":
        if not parse_weekly(f"{parts[1]} {parts[2]}"):
            bot.reply(chat_id, "Shakl: /briefing weekly yakshanba 20:00")
            return
        db.set_setting("brief_weekly", f"{parts[1]} {parts[2]}")
    elif parts:
        bot.reply(chat_id, "/briefing on | off | morning 07:00 | evening 21:30 | weekly yakshanba 20:00")
        return
    bot.reply(chat_id, f"Rejali xabarlar: {'yoqilgan' if life.briefing_on() else 'o`chirilgan'}\n"
                       f"Ertalab (reja): {life.brief_setting('brief_morning')}\n"
                       f"Kechqurun (kun yakuni): {life.brief_setting('brief_evening')}\n"
                       f"Haftalik tahlil: {life.brief_setting('brief_weekly')}\n"
                       f"Yoqish: /briefing on")
