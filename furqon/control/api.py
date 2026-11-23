"""Telefon ilovasi uchun buyruq API'si (/api/v1/commands). Kirish: qurilma tokeni (Bearer)."""
from __future__ import annotations

import time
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
        did = g.device["id"]
        try:
            wait = max(0, min(25, int(request.args.get("wait", 0))))
        except ValueError:
            wait = 0
        end = time.time() + wait
        while True:
            control.store.expire()
            # Server kaliti o'chiq bo'lsa telefonga hech narsa berilmaydi (ishonch oynasi bundan mustasno: u egasining o'z qarori)
            ok = control.trust_active(did) or (control.enabled() and control.store.ctl(did)["allowed"])
            items = control.fetch_for_device(did) if ok else []
            if items or time.time() >= end or (wait and not ok):
                break
            time.sleep(1.0)
        return jsonify({"ok": True, "items": items, "trust": control.trust_active(did)})

    @bp.get("/trust")
    @auth
    def trust_get():
        until = control.trust_until(g.device["id"])
        return jsonify({"ok": True, "active": until > time.time(), "remaining_s": max(0, int(until - time.time()))})

    @bp.post("/trust")
    @auth
    def trust_set():
        d = request.get_json(silent=True)
        try:
            minutes = int((d or {}).get("minutes"))
            until = control.set_trust(g.device["id"], minutes)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "minutes: 0, 5, 10 yoki 60"}), 400
        return jsonify({"ok": True, "active": until > time.time(), "remaining_s": max(0, int(until - time.time()))})

    @bp.post("/commands/<int:cid>/result")
    @auth
    def result(cid: int):
        d = request.get_json(silent=True)
        d = d if isinstance(d, dict) else {}
        ok, err = control.report(g.device["id"], cid, str(d.get("status", "")), str(d.get("text", ""))[:6000])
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
