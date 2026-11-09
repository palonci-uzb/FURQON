"""Telefon ilovasi uchun buyruq API'si (/api/v1/commands). Kirish: qurilma tokeni (Bearer)."""
from __future__ import annotations

from functools import wraps

from flask import Blueprint, g, jsonify, request

MAX_SHOT = 3_000_000


def create_blueprint(notify_store, control) -> Blueprint:
    bp = Blueprint("api_control", __name__, url_prefix="/api/v1")

    def auth(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            h = request.headers.get("Authorization", "")
            token = h[7:].strip() if h.lower().startswith("bearer ") else ""
            dev = notify_store.device_by_token(token) if token else None
            if dev is None:
                return jsonify({"ok": False, "error": "unauthorized"}), 401
            g.device = dev
            return fn(*a, **kw)
        return wrapper

    @bp.get("/commands")
    @auth
    def commands():
        notify_store.touch_device(g.device["id"])
        control.store.expire()
        # Server kaliti o'chiq bo'lsa telefonga hech narsa berilmaydi (qo'shimcha himoya)
        items = control.fetch_for_device(g.device["id"]) if control.enabled() and control.store.ctl(g.device["id"])["allowed"] else []
        return jsonify({"ok": True, "items": items})

    @bp.post("/commands/<int:cid>/result")
    @auth
    def result(cid: int):
        d = request.get_json(silent=True)
        d = d if isinstance(d, dict) else {}
        ok, err = control.report(g.device["id"], cid, str(d.get("status", "")), str(d.get("text", ""))[:300])
        return (jsonify({"ok": True}), 200) if ok else (jsonify({"ok": False, "error": err}), 404 if err == "not_found" else 409)

    @bp.post("/commands/<int:cid>/screenshot")
    @auth
    def screenshot(cid: int):
        if (request.content_length or 0) > MAX_SHOT:
            return jsonify({"ok": False, "error": "too_large"}), 413
        data = request.get_data(cache=False)
        if len(data) > MAX_SHOT:
            return jsonify({"ok": False, "error": "too_large"}), 413
        ok, err = control.accept_screenshot(g.device["id"], cid, data)
        if ok:
            return jsonify({"ok": True})
        code = {"not_found": 404, "not_active": 409, "not_image": 400, "forbidden": 403}.get(err, 400)
        return jsonify({"ok": False, "error": err}), code

    return bp
