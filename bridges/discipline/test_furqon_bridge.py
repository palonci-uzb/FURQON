"""Discipline ko'prigi sinovi. Ishga tushirish (Discipline papkasida):  pytest tests/test_furqon_bridge.py"""
import json

import pytest

from app import create_app, db
from app import furqon_signing as sg
from app.models import User

KEY = "k" * 40
TG = 777001


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setenv("FURQON_BRIDGE_KEY", KEY)
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://", "SECRET_KEY": "t"})
    with app.app_context():
        u = User(username="ali", display_name="Ali", password_hash="x", telegram_id=TG)
        db.session.add(u)
        db.session.commit()
    return app.test_client()


def call(c, method, target, payload=None, key=KEY, user=TG, headers=None):
    body = b"" if payload is None else json.dumps(payload).encode()
    h = sg.sign_headers(key, user, method, target, body)
    h.update(headers or {})
    if body:
        h["Content-Type"] = "application/json"
    return c.open(target, method=method, data=body or None, headers=h)


def test_ping_and_auth(env):
    assert call(env, "GET", "/api/furqon/ping").get_json()["project"] == "discipline"
    assert env.get("/api/furqon/ping").status_code == 401
    assert call(env, "GET", "/api/furqon/ping", key="x" * 40).status_code == 401
    assert call(env, "GET", "/api/furqon/ping", user=1).status_code == 403


def test_replay_rejected(env):
    h = sg.sign_headers(KEY, TG, "GET", "/api/furqon/ping")
    assert env.get("/api/furqon/ping", headers=h).status_code == 200
    assert env.get("/api/furqon/ping", headers=h).status_code == 401


def test_disabled_without_key(env, monkeypatch):
    monkeypatch.setenv("FURQON_BRIDGE_KEY", "")
    assert call(env, "GET", "/api/furqon/ping").status_code == 404


def test_add_list_complete(env):
    r = call(env, "POST", "/api/furqon/tasks", {"title": "Ingliz takrori", "start_time": "21:00", "duration_min": 30})
    assert r.status_code == 201 and r.get_json()["duplicate"] is False
    tid = r.get_json()["task"]["id"]
    again = call(env, "POST", "/api/furqon/tasks", {"title": "Ingliz takrori", "start_time": "21:00"})
    assert again.status_code == 200 and again.get_json()["duplicate"] is True
    lst = call(env, "GET", "/api/furqon/tasks").get_json()
    assert lst["summary"]["total"] == 1 and lst["tasks"][0]["id"] == tid
    done = call(env, "POST", f"/api/furqon/tasks/{tid}/complete")
    assert done.status_code == 200 and done.get_json()["task"]["done"] is True
    s = call(env, "GET", "/api/furqon/summary").get_json()
    assert s["done"] == 1 and s["percent"] == 100


def test_bad_input(env):
    assert call(env, "POST", "/api/furqon/tasks", {"title": ""}).status_code == 400
    assert call(env, "POST", "/api/furqon/tasks", {"title": "x", "start_time": "99:99"}).status_code == 400
    assert call(env, "POST", "/api/furqon/tasks/999/complete").status_code == 400


def test_other_users_task_not_reachable(env):
    app = env.application
    with app.app_context():
        db.session.add(User(username="vali", display_name="Vali", password_hash="x", telegram_id=555))
        db.session.commit()
    tid = call(env, "POST", "/api/furqon/tasks", {"title": "Mening vazifam"}).get_json()["task"]["id"]
    assert call(env, "POST", f"/api/furqon/tasks/{tid}/complete", user=555).status_code == 400


def test_normal_csrf_still_enforced(env):
    assert env.post("/api/tasks", json={"title": "x"}).status_code in (400, 401)


def test_patch_task_changes_time_and_title(env):
    tid = call(env, "POST", "/api/furqon/tasks", {"title": "Sport", "start_time": "06:00", "duration_min": 40}).get_json()["task"]["id"]
    r = call(env, "PATCH", f"/api/furqon/tasks/{tid}", {"start_time": "06:20", "title": "Sport 2"})
    assert r.status_code == 200 and r.get_json()["task"]["start_time"] == "06:20" and r.get_json()["task"]["title"] == "Sport 2"
    assert call(env, "PATCH", f"/api/furqon/tasks/{tid}", {"start_time": "99:99"}).status_code == 400
    assert call(env, "PATCH", "/api/furqon/tasks/9999", {"title": "x"}).status_code == 400


def test_delete_task_rules(env):
    t1 = call(env, "POST", "/api/furqon/tasks", {"title": "A"}).get_json()["task"]["id"]
    t2 = call(env, "POST", "/api/furqon/tasks", {"title": "B"}).get_json()["task"]["id"]
    assert call(env, "DELETE", f"/api/furqon/tasks/{t1}").status_code == 200
    call(env, "POST", f"/api/furqon/tasks/{t2}/complete")
    assert call(env, "DELETE", f"/api/furqon/tasks/{t2}").status_code == 409     # bajarilgan: XP buzilmasin
    assert call(env, "GET", "/api/furqon/tasks").get_json()["summary"]["total"] == 1


def test_cannot_edit_or_delete_other_users_task(env):
    app = env.application
    with app.app_context():
        db.session.add(User(username="vali", display_name="Vali", password_hash="x", telegram_id=555))
        db.session.commit()
    tid = call(env, "POST", "/api/furqon/tasks", {"title": "Mening vazifam"}).get_json()["task"]["id"]
    assert call(env, "PATCH", f"/api/furqon/tasks/{tid}", {"title": "Hack"}, user=555).status_code == 400
    assert call(env, "DELETE", f"/api/furqon/tasks/{tid}", user=555).status_code == 400
    assert call(env, "GET", "/api/furqon/tasks").get_json()["tasks"][0]["title"] == "Mening vazifam"


def test_v2_history_overview_export_and_isolation(env):
    app = env.application
    with app.app_context():
        db.session.add(User(username="vali", display_name="Vali", password_hash="x", telegram_id=777002))
        db.session.commit()
    t1 = call(env, "POST", "/api/furqon/tasks", {"title": "Mening vazifam", "start_time": "08:00"}).get_json()["task"]["id"]
    call(env, "POST", "/api/furqon/tasks", {"title": "Bajarilmagan"})
    call(env, "POST", f"/api/furqon/tasks/{t1}/complete")
    # boshqa foydalanuvchi o'zinikini yaratadi
    other = call(env, "POST", "/api/furqon/tasks", {"title": "Vali sirli"}, user=777002).get_json()["task"]["id"]
    # men uning vazifasiga tegolmayman
    assert call(env, "POST", f"/api/furqon/tasks/{other}/complete").status_code in (400, 404)
    assert call(env, "PATCH", f"/api/furqon/tasks/{other}", {"title": "buzildi"}).status_code in (400, 404)
    h = call(env, "GET", "/api/furqon/history?days=3").get_json()
    assert h["ok"] and h["total"] == 2 and h["done"] == 1 and len(h["days"]) == 3
    assert "Bajarilmagan" in h["days"][-1]["pending"] and "08:00 Mening vazifam" in h["days"][-1]["completed"]
    ov = call(env, "GET", "/api/furqon/overview").get_json()
    assert ov["tasks_total"] == 2 and ov["tasks_done"] == 1
    ex = call(env, "GET", "/api/furqon/export").get_json()["data"]
    txt = json.dumps(ex)
    assert len(ex["tasks"]) == 2 and "Vali sirli" not in txt and "password" not in txt and "telegram" not in txt
    rg = call(env, "GET", "/api/furqon/tasks/range?days=1").get_json()
    assert rg["ok"] and len(rg["tasks"]) == 2
    assert call(env, "POST", f"/api/furqon/tasks/{t1}/undo").get_json()["task"]["done"] is False
    r = call(env, "POST", "/api/furqon/routines", {"title": "Mashq", "weekdays": "0123456"})
    assert r.status_code == 201
    c = call(env, "POST", "/api/furqon/challenges", {"title": "30 kun", "target_days": 30}).get_json()["challenge"]["id"]
    assert call(env, "POST", f"/api/furqon/challenges/{c}/checkin").status_code == 200
    assert call(env, "GET", "/api/furqon/challenges").get_json()["challenges"]
    assert call(env, "DELETE", f"/api/furqon/challenges/{c}").status_code == 200
