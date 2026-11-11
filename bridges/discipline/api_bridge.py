"""FURQON ko'prigi (Discipline tomoni). app/ papkasiga qo'yiladi; apply_discipline.py ulaydi.

Marshrutlar (HMAC imzosi talab qiladi; sessiya/CSRF kerak emas):
  GET  /api/furqon/ping
  GET  /api/furqon/summary
  GET  /api/furqon/tasks?date=YYYY-MM-DD
  POST /api/furqon/tasks                 {title, date?, start_time?, duration_min?, note?}   (takror: mavjudini qaytaradi)
  POST /api/furqon/tasks/<id>/complete   (Discipline'ning o'z XP/combo mantig'i bilan)
  PATCH  /api/furqon/tasks/<id>          {title?, date?, start_time?, duration_min?, note?}   (faqat shu foydalanuvchining vazifasi)
  DELETE /api/furqon/tasks/<id>          (bajarilmagan vazifa; bajarilganini o'chirmaydi: XP buzilmasin)
Kengaytma (v2, hammasi faqat shu foydalanuvchi akkaunti):
  GET  /tasks/range?from=&to=            oraliq (<= 366 kun)
  POST /tasks/<id>/undo                  bajarildini bekor qilish
  GET  /history?days=30                  kunma-kun: jami/bajarilgan/foiz + bajarilmaganlar ro'yxati
  GET  /overview                         umumiy: XP/daraja, jami bajarilgan, odat/challenge/boss/sandiq/relik soni
  GET  /export                           to'liq zaxira (parol va tokenlarsiz) - FURQON saqlaydi
  GET/POST /routines, DELETE /routines/<id>;  GET/POST /challenges, POST /challenges/<id>/checkin|uncheck, DELETE /challenges/<id>

Foydalanuvchi: sarlavhadagi Telegram ID -> users.telegram_id. Bog'lanmagan bo'lsa 403
(avval Mini App orqali kirib, akkauntni Telegram bilan bog'lash kerak). Kalit FURQON_BRIDGE_KEY yo'q bo'lsa ko'prik 404.
"""
import os

from flask import Blueprint, g, jsonify, request

from . import api as dapi
from . import furqon_signing as sg
from . import xp as xpmod
import datetime as _dt

from .models import (ActivityEvent, Boss, Challenge, ChallengeCheckin, Chest, FocusSession, Routine, Task, User,
                     UserItem)

bp = Blueprint("furqon_bridge", __name__, url_prefix="/api/furqon")
_cache = sg.NonceCache()
VERSION = "1"


def _target():
    qs = request.query_string.decode("utf-8", "ignore")
    return request.path + ("?" + qs if qs else "")


@bp.before_request
def _auth():
    key = os.environ.get("FURQON_BRIDGE_KEY", "")
    if len(key) < sg.MIN_KEY_LEN:
        return jsonify(ok=False, error="topilmadi"), 404
    ok, why, user = sg.verify(key, request.headers, request.method, _target(), request.get_data(), _cache)
    if not ok:
        print("furqon-bridge rad etildi:", why)
        return jsonify(ok=False, error="imzo noto'g'ri"), 401
    try:
        tg = int(user)
    except ValueError:
        return jsonify(ok=False, error="foydalanuvchi noto'g'ri"), 400
    u = User.query.filter_by(telegram_id=tg).first()
    if u is None:
        return jsonify(ok=False, error="forbidden: bu Telegram ID bilan Discipline akkaunti bog'lanmagan"), 403
    g.user = u  # Discipline'ning o'z funksiyalari (user_today, materialize, _set_done) shuni ishlatadi
    return None


def _day_tasks(day):
    dapi.materialize(day)
    tasks = sorted(Task.query.filter_by(user_id=g.user.id, planned_date=day).all(), key=dapi.task_sort_key)
    done = sum(1 for t in tasks if t.done)
    return tasks, {"total": len(tasks), "done": done, "percent": round(100 * done / len(tasks)) if tasks else 0}


@bp.get("/ping")
def ping():
    return jsonify(ok=True, project="discipline", version=VERSION)


@bp.get("/summary")
def summary():
    tasks, s = _day_tasks(dapi.user_today())
    info = xpmod.level_info(dapi.xp_total())
    return jsonify(ok=True, total=s["total"], done=s["done"], percent=s["percent"],
                   level=info.get("level"), xp=dapi.xp_total(),
                   pending=[t.title for t in tasks if not t.done][:5])


@bp.get("/tasks")
def list_tasks():
    day = dapi.parse_date(request.args.get("date"), default=dapi.user_today())
    tasks, s = _day_tasks(day)
    return jsonify(ok=True, date=day.isoformat(), tasks=[t.to_dict() for t in tasks], summary=s)


@bp.post("/tasks")
def add_task():
    d = dapi.body()
    title = dapi.clean_text(d.get("title"), "Nomi", 80, required=True)
    day = dapi.parse_date(d.get("date"), default=dapi.user_today())
    start = dapi.clean_time(d.get("start_time"))
    same = Task.query.filter_by(user_id=g.user.id, planned_date=day, title=title, start_time=start).first()
    if same:
        return jsonify(ok=True, duplicate=True, task=same.to_dict())
    t = Task(user_id=g.user.id, title=title, note=dapi.clean_text(d.get("note"), "Izoh", 300),
             planned_date=day, start_time=start, duration_min=dapi.clean_duration(d.get("duration_min")))
    dapi.db.session.add(t)
    dapi.chatlog.add_event(g.user.id, "task_add", t.title)
    dapi.db.session.commit()
    return jsonify(ok=True, duplicate=False, task=t.to_dict()), 201


@bp.post("/tasks/<int:task_id>/complete")
def complete(task_id):
    return dapi._set_done(task_id, True)


@bp.patch("/tasks/<int:task_id>")
def update_task(task_id):
    t, d = dapi.own_or_404(Task, task_id), dapi.body()      # faqat g.user vazifasi, aks holda "Topilmadi"
    if "title" in d:
        t.title = dapi.clean_text(d["title"], "Nomi", 80, required=True)
    if "note" in d:
        t.note = dapi.clean_text(d["note"], "Izoh", 300)
    if "date" in d:
        t.planned_date = dapi.parse_date(d["date"])
    if "start_time" in d:
        t.start_time = dapi.clean_time(d["start_time"])
    if "duration_min" in d:
        t.duration_min = dapi.clean_duration(d["duration_min"])
    dapi.chatlog.add_event(g.user.id, "task_edit", t.title)
    dapi.db.session.commit()
    return jsonify(ok=True, task=t.to_dict())


@bp.delete("/tasks/<int:task_id>")
def delete_task(task_id):
    t = dapi.own_or_404(Task, task_id)
    if t.done:
        return jsonify(ok=False, error="bajarilgan vazifani o'chirib bo'lmaydi (XP saqlansin)"), 409
    dapi.chatlog.add_event(g.user.id, "task_delete", t.title)
    dapi.db.session.delete(t)
    dapi.db.session.commit()
    return jsonify(ok=True)


# ======================= v2: to'liq kuzatuv va boshqaruv =======================
MAX_RANGE = 366


def _iso(v):
    return v.isoformat() if v is not None else None


def _range():
    today = dapi.user_today()
    a = dapi.parse_date(request.args.get("from"), default=today - _dt.timedelta(days=6))
    b = dapi.parse_date(request.args.get("to"), default=today)
    if b < a:
        a, b = b, a
    if (b - a).days >= MAX_RANGE:
        a = b - _dt.timedelta(days=MAX_RANGE - 1)
    return a, b


@bp.get("/tasks/range")
def tasks_range():
    a, b = _range()
    rows = (Task.query.filter(Task.user_id == g.user.id, Task.planned_date >= a, Task.planned_date <= b)
            .order_by(Task.planned_date, Task.start_time, Task.id).all())
    return jsonify(ok=True, **{"from": a.isoformat(), "to": b.isoformat()}, tasks=[t.to_dict() for t in rows])


@bp.post("/tasks/<int:task_id>/undo")
def undo(task_id):
    return dapi._set_done(task_id, False)


@bp.get("/history")
def history():
    try:
        days = max(1, min(MAX_RANGE, int(request.args.get("days", 30))))
    except ValueError:
        days = 30
    today = dapi.user_today()
    start = today - _dt.timedelta(days=days - 1)
    rows = Task.query.filter(Task.user_id == g.user.id, Task.planned_date >= start, Task.planned_date <= today).all()
    by = {}
    for t in rows:
        d = by.setdefault(t.planned_date, {"done": [], "missed": []})
        d["done" if t.done else "missed"].append(t.title if not t.start_time else f"{t.start_time} {t.title}")
    out = []
    for i in range(days):
        day = start + _dt.timedelta(days=i)
        d = by.get(day, {"done": [], "missed": []})
        tot = len(d["done"]) + len(d["missed"])
        out.append({"date": day.isoformat(), "total": tot, "done": len(d["done"]),
                    "percent": round(100 * len(d["done"]) / tot) if tot else None,
                    # bugungi kun hali tugamagan: "bajarilmagan" emas, "kutilmoqda"
                    ("pending" if day == today else "missed"): d["missed"][:30], "completed": d["done"][:30]})
    tot = sum(x["total"] for x in out)
    dn = sum(x["done"] for x in out)
    return jsonify(ok=True, days=out, total=tot, done=dn, percent=round(100 * dn / tot) if tot else 0)


@bp.get("/overview")
def overview():
    uid = g.user.id
    info = xpmod.level_info(dapi.xp_total())
    q = Task.query.filter_by(user_id=uid)
    return jsonify(ok=True, user=g.user.display_name, level=info.get("level"), xp=info.get("total"),
                   tasks_total=q.count(), tasks_done=q.filter_by(done=True).count(),
                   routines=Routine.query.filter_by(user_id=uid, active=True).count(),
                   challenges=Challenge.query.filter_by(user_id=uid, archived=False).count(),
                   bosses=Boss.query.filter_by(user_id=uid).count(),
                   bosses_defeated=Boss.query.filter(Boss.user_id == uid, Boss.defeated_at.isnot(None)).count(),
                   focus_minutes=sum(f.minutes for f in FocusSession.query.filter_by(user_id=uid).all()),
                   items=UserItem.query.filter_by(user_id=uid).count(),
                   goal_area=g.user.goal_area, goal_text=g.user.goal_text, timezone=g.user.timezone)


@bp.get("/export")
def export():
    """Faqat shu foydalanuvchi: parol hash'i, tokenlar, Telegram ID chiqmaydi."""
    u, uid = g.user, g.user.id
    ch = Challenge.query.filter_by(user_id=uid).all()
    cid = [c.id for c in ch]
    checks = ChallengeCheckin.query.filter(ChallengeCheckin.challenge_id.in_(cid)).all() if cid else []

    def row(o, cols):
        return {c: (_iso(getattr(o, c)) if hasattr(getattr(o, c), "isoformat") else getattr(o, c)) for c in cols}

    data = {
        "version": VERSION, "exported_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "user": row(u, ["username", "display_name", "created_at", "timezone", "goal_area", "goal_text", "active_theme", "active_skin"]),
        "xp_total": dapi.xp_total(),
        "routines": [row(r, ["id", "title", "start_time", "duration_min", "weekdays", "start_date", "active", "created_at"])
                     for r in Routine.query.filter_by(user_id=uid).all()],
        "tasks": [row(t, ["id", "routine_id", "title", "note", "planned_date", "start_time", "duration_min", "done", "xp", "completed_at", "created_at"])
                  for t in Task.query.filter_by(user_id=uid).order_by(Task.planned_date, Task.id).all()],
        "challenges": [row(c, ["id", "title", "description", "target_days", "start_date", "archived"]) for c in ch],
        "checkins": [row(k, ["challenge_id", "day", "auto", "xp"]) for k in checks],
        "bosses": [row(b, ["id", "title", "kind", "tier", "target", "start_date", "end_date", "defeated_at", "archived"])
                   for b in Boss.query.filter_by(user_id=uid).all()],
        "focus": [row(f, ["id", "label", "planned_min", "started_at", "ended_at", "status", "minutes", "xp"])
                  for f in FocusSession.query.filter_by(user_id=uid).all()],
        "items": [row(i, ["kind", "code", "source", "xp", "acquired_at"]) for i in UserItem.query.filter_by(user_id=uid).all()],
        "chests": [row(c, ["ref", "tier", "created_at", "opened_at", "result_kind", "result_code", "result_rarity"])
                   for c in Chest.query.filter_by(user_id=uid).all()],
        "activity": [row(a, ["kind", "text", "created_at"]) for a in
                     ActivityEvent.query.filter_by(user_id=uid).order_by(ActivityEvent.id.desc()).limit(500).all()],
    }
    return jsonify(ok=True, data=data)


@bp.get("/routines")
def routines_list():
    return dapi.list_routines()


@bp.post("/routines")
def routines_add():
    return dapi.create_routine()


@bp.delete("/routines/<int:rid>")
def routines_del(rid):
    return dapi.delete_routine(rid)


@bp.get("/challenges")
def challenges_list():
    return dapi.list_challenges()


@bp.post("/challenges")
def challenges_add():
    return dapi.create_challenge()


@bp.post("/challenges/<int:cid>/checkin")
def challenges_check(cid):
    return dapi.checkin(cid)


@bp.post("/challenges/<int:cid>/uncheck")
def challenges_uncheck(cid):
    return dapi.uncheck(cid)


@bp.delete("/challenges/<int:cid>")
def challenges_del(cid):
    return dapi.delete_challenge(cid)
