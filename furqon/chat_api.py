"""Ilova ichidagi chat va bosh ekran API'si (/api/v1/chat, /api/v1/home, /api/v1/apps). Kirish: qurilma tokeni (Bearer).
Chat Telegramdagi bilan BIR XIL miya: xotira, xarakter, AI amallari, kun rejasi. Faqat javob Telegramga emas, ilovaga qaytadi."""
from __future__ import annotations

import threading
import time
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request

MAX_TEXT = 4000
LABELS = {"aios": "Grow Up", "discipline": "Discipline", "exercise": "Exercise"}
ICONS = {"aios": "📚", "discipline": "🛡", "exercise": "💪"}


def app_line(name: str, d: dict | None) -> str:
    if not d:
        return "ma'lumot yo'q"
    if name == "discipline":
        return f"bugun {d.get('done', 0)}/{d.get('total', 0)} vazifa"
    if name == "aios":
        return f"{d.get('words_total', 0)} so'z, takrorlash {d.get('due', 0)}, streak {d.get('streak', 0)}"
    return ""


def create_blueprint(notify_store, cfg) -> Blueprint:
    bp = Blueprint("api_chat", __name__, url_prefix="/api/v1")
    lock = threading.Lock()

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

    def bot():
        return current_app.config.get("FURQON_BOT")

    @bp.post("/chat")
    @auth
    def chat():
        b = bot()
        if b is None or b.owner_id is None:
            return jsonify({"ok": False, "error": "not_ready"}), 503
        d = request.get_json(silent=True)
        text = str((d or {}).get("text", "")).strip()
        if not text or len(text) > MAX_TEXT:
            return jsonify({"ok": False, "error": "bad_text"}), 400
        notify_store.touch_device(g.device["id"])
        owner = b.owner_id
        with lock, b.capture() as sink:
            b.handle_update({"update_id": 0, "message": {"message_id": int(time.time() * 1000) % 2_000_000_000,
                                                          "chat": {"id": owner, "type": "private"}, "from": {"id": owner},
                                                          "text": text}})
        brain = {"active": [], "related": []}
        try:
            if b.mind:
                rc = b.mind.neurons.recall(text)
                brain = {"active": rc["active"][:6], "related": [x for x, _ in rc["related"]][:6]}
        except Exception:  # noqa: BLE001
            pass
        return jsonify({"ok": True, "messages": list(sink) or ["…"], "brain": brain})

    @bp.get("/brain")
    @auth
    def brain_graph():
        b = bot()
        if b is None or not b.mind:
            return jsonify({"ok": True, "nodes": [], "links": []})
        return jsonify({"ok": True, **b.mind.neurons.graph(40)})

    @bp.get("/apps")
    @auth
    def apps():
        b = bot()
        conn = b.connectors if b else None
        out = []
        if conn:
            for name, c in conn.connectors.items():
                ok = bool(c.configured)
                out.append({"name": name, "label": LABELS.get(name, c.project.label), "icon": ICONS.get(name, "🔗"),
                            "connected": ok, "line": app_line(name, conn.summary_data(name)) if ok else "ulanmagan",
                            "sync": bool(ok and conn.sync_on(name))})
        return jsonify({"ok": True, "apps": out})

    @bp.get("/registry")
    @auth
    def registry():
        b = bot()
        a = b.apps if b else None
        return jsonify({"ok": True, "apps": a.all_with_usage() if a else []})

    @bp.post("/usage")
    @auth
    def usage():
        b = bot()
        a = b.apps if b else None
        d = request.get_json(silent=True)
        if a is None or not isinstance(d, dict):
            return jsonify({"ok": False, "error": "bad_request"}), 400
        try:
            n = a.record_usage(g.device["id"], d.get("day", ""), d.get("items"))
        except ValueError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
        notify_store.touch_device(g.device["id"])
        return jsonify({"ok": True, "saved": n})

    @bp.get("/home")
    @auth
    def home():
        b = bot()
        notify_store.touch_device(g.device["id"])
        plan = b.plan if b else None
        info = {"done": 0, "total": 0, "next": None}
        if plan:
            rows = plan._rows()
            info["total"] = len(rows)
            info["done"] = sum(1 for r in rows if r["status"] == "done")
            nxt = next((r for r in rows if r["status"] in ("running", "planned")), None)
            if nxt:
                from .plan.engine import hhmm
                info["next"] = {"name": nxt["name"], "time": hhmm(nxt["start_min"]), "running": nxt["status"] == "running"}
        mind = b.mind if b else None
        return jsonify({"ok": True, "plan": info, "mind": mind.status_line() if mind else "",
                        "ai_ready": bool(b and b.router and b.router.active_count())})

    return bp
