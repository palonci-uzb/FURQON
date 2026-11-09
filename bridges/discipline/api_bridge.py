"""FURQON ko'prigi (Discipline tomoni). app/ papkasiga qo'yiladi; apply_discipline.py ulaydi.

Marshrutlar (HMAC imzosi talab qiladi; sessiya/CSRF kerak emas):
  GET  /api/furqon/ping
  GET  /api/furqon/summary
  GET  /api/furqon/tasks?date=YYYY-MM-DD
  POST /api/furqon/tasks                 {title, date?, start_time?, duration_min?, note?}   (takror: mavjudini qaytaradi)
  POST /api/furqon/tasks/<id>/complete   (Discipline'ning o'z XP/combo mantig'i bilan)
  PATCH  /api/furqon/tasks/<id>          {title?, date?, start_time?, duration_min?, note?}   (faqat shu foydalanuvchining vazifasi)
  DELETE /api/furqon/tasks/<id>          (bajarilmagan vazifa; bajarilganini o'chirmaydi: XP buzilmasin)

Foydalanuvchi: sarlavhadagi Telegram ID -> users.telegram_id. Bog'lanmagan bo'lsa 403
(avval Mini App orqali kirib, akkauntni Telegram bilan bog'lash kerak). Kalit FURQON_BRIDGE_KEY yo'q bo'lsa ko'prik 404.
"""
import os

from flask import Blueprint, g, jsonify, request

from . import api as dapi
from . import furqon_signing as sg
from . import xp as xpmod
from .models import Task, User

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
