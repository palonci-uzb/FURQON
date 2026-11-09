"""Android ilova uchun HTTP API (/api/v1). Shartnoma: docs/ANDROID_API.md"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, g, jsonify, request

from .store import NotifyStore, from_iso, iso

UTC = timezone.utc
CAP_KEYS = ("notifications", "exact_alarm", "battery_unrestricted", "full_screen", "overlay",
            "accessibility", "microphone", "usage_access", "control", "screenshot")


class _Limiter:
    """Ulash kodini topishga urinishlarni cheklaydi: 10 daqiqada 8 ta xato."""

    def __init__(self, limit: int = 8, window: float = 600.0, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def blocked(self, key: str) -> bool:
        with self._lock:
            now = self.clock()
            lst = [t for t in self._fails.get(key, []) if now - t < self.window]
            self._fails[key] = lst
            return len(lst) >= self.limit

    def fail(self, key: str) -> None:
        with self._lock:
            self._fails.setdefault(key, []).append(self.clock())


def create_blueprint(store: NotifyStore, tz, limiter: _Limiter | None = None) -> Blueprint:
    bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")
    limiter = limiter or _Limiter()

    def client_ip() -> str:
        fwd = request.headers.get("X-Forwarded-For", "")
        return (fwd.split(",")[0].strip() if fwd else request.remote_addr) or "?"

    def auth(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            h = request.headers.get("Authorization", "")
            token = h[7:].strip() if h.lower().startswith("bearer ") else ""
            dev = store.device_by_token(token) if token else None
            if dev is None:
                return jsonify({"ok": False, "error": "unauthorized"}), 401
            g.device = dev
            return fn(*a, **kw)
        return wrapper

    def body() -> dict:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    @bp.post("/register")
    def register():
        ip = client_ip()
        if limiter.blocked(ip):
            return jsonify({"ok": False, "error": "too_many_attempts"}), 429
        d = body()
        code = str(d.get("code", "")).strip()
        if not code or not store.consume_pair_code(code):
            limiter.fail(ip)
            return jsonify({"ok": False, "error": "invalid_code"}), 403
        device_id, token = store.register_device(str(d.get("name", "")), str(d.get("platform", "android")),
                                                 d.get("fcm_token") or None)
        caps = d.get("caps")
        if isinstance(caps, dict):
            store.touch_device(device_id, caps={k: v for k, v in caps.items() if k in CAP_KEYS})
        return jsonify({"ok": True, "device_id": device_id, "token": token, "tz": str(tz)}), 201

    @bp.post("/device")
    @auth
    def device_update():
        d = body()
        caps = d.get("caps")
        store.touch_device(g.device["id"],
                           fcm_token=d["fcm_token"] if "fcm_token" in d else None,
                           caps={k: v for k, v in caps.items() if k in CAP_KEYS} if isinstance(caps, dict) else None)
        return jsonify({"ok": True})

    @bp.post("/heartbeat")
    @auth
    def heartbeat():
        store.touch_device(g.device["id"])
        return jsonify({"ok": True, "server_time": iso(datetime.now(UTC))})

    @bp.get("/sync")
    @auth
    def sync():
        store.touch_device(g.device["id"])
        now = datetime.now(UTC)
        snap = store.sync_snapshot(now)
        return jsonify({"ok": True, "version": snap["version"], "alarms": snap["alarms"],
                        "reminders": snap["reminders"], "tz": str(tz), "server_time": iso(now)})

    @bp.get("/pending")
    @auth
    def pending():
        store.touch_device(g.device["id"])
        rows = store.pending_for_device(g.device["id"], datetime.now(UTC) - timedelta(days=3))
        items = [{"id": n["id"], "kind": n["kind"], "title": n["title"], "body": n["body"],
                  "priority": n["priority"], "due": n["due_at"]} for n in rows]
        return jsonify({"ok": True, "items": items})

    @bp.post("/ack")
    @auth
    def ack():
        d = body()
        try:
            nid = int(d.get("id"))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "bad_id"}), 400
        n = store.get_notification(nid)
        if n is None:
            return jsonify({"ok": False, "error": "not_found"}), 404
        action = str(d.get("action", "read"))
        if action == "snooze":
            minutes = max(1, min(int(d.get("minutes", 5) or 5), 120))
            store.ack(nid)
            new = store.add_notification(n["title"], datetime.now(UTC) + timedelta(minutes=minutes), n["body"],
                                         n["kind"], n["priority"], "snooze", "", n["target"])
            return jsonify({"ok": True, "snoozed_id": new})
        store.ack(nid)
        store.touch_device(g.device["id"])
        return jsonify({"ok": True})

    return bp
