"""Ilova ichidagi chat va bosh ekran API'si (/api/v1/chat, /api/v1/home, /api/v1/apps). Kirish: qurilma tokeni (Bearer).
Chat Telegramdagi bilan BIR XIL miya: xotira, xarakter, AI amallari, kun rejasi. Faqat javob Telegramga emas, ilovaga qaytadi."""
from __future__ import annotations

import base64
import uuid
import binascii
import threading
import time
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request

from . import live as live_mod
from .ai import stt as stt_mod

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

    @bp.post("/pair/new")
    @auth
    def pair_new():
        """Ulangan qurilmadan yangi qurilma (planshet) uchun bir martalik kod. Telegram kerak emas."""
        import sqlite3 as _sq  # noqa: F401
        code = notify_store.create_pair_code()
        server = request.host_url.rstrip("/")
        if server.startswith("http://") and "onrender.com" in server:
            server = "https://" + server[len("http://"):]
        return jsonify({"ok": True, "code": code, "server": server, "minutes": 10})

    @bp.get("/dl/<token>/<name>")
    def download(token, name):
        """Hujjat yuklab olish. Havola tasodifiy (128 bit) va 3 soatdan keyin o'chadi."""
        import re as _re
        from pathlib import Path as _P
        from flask import send_from_directory
        if not _re.fullmatch(r"[0-9a-f]{32}", token) or not _re.fullmatch(r"[\w.\-]{1,60}", name):
            return jsonify({"ok": False, "error": "not_found"}), 404
        folder = _P(cfg.db_path).parent / "files" / token
        if not (folder / name).is_file():
            return jsonify({"ok": False, "error": "not_found"}), 404
        return send_from_directory(str(folder), name, as_attachment=True)

    @bp.post("/chat/image")
    @auth
    def chat_image():
        """Rasm yuborish (kamera/galereya). Telegramdagi rasm bilan bir xil yo'l: AI ko'radi va javob beradi."""
        b = bot()
        if b is None or b.owner_id is None:
            return jsonify({"ok": False, "error": "not_ready"}), 503
        d = request.get_json(silent=True) or {}
        raw = d.get("image_b64")
        if not isinstance(raw, str) or not raw or len(raw) > 6_000_000:
            return jsonify({"ok": False, "error": "bad_image"}), 400
        try:
            data = base64.b64decode(raw, validate=True)
        except (ValueError, TypeError):
            return jsonify({"ok": False, "error": "bad_image"}), 400
        if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or data[:4] == b"RIFF"):
            return jsonify({"ok": False, "error": "bad_image"}), 400
        caption = str(d.get("text", "")).strip()[:MAX_TEXT]
        notify_store.touch_device(g.device["id"])
        owner = b.owner_id
        fid = "web:" + uuid.uuid4().hex
        if len(b.web_files) > 8:
            b.web_files.pop(next(iter(b.web_files)))
        b.web_files[fid] = data
        mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
        msg = {"message_id": int(time.time() * 1000) % 2_000_000_000, "chat": {"id": owner, "type": "private"},
               "from": {"id": owner}, "photo": [{"file_id": fid, "file_size": len(data), "width": 0, "height": 0}]}
        if caption:
            msg["caption"] = caption
        with lock, b.capture() as sink:
            b.handle_update({"update_id": 0, "message": msg})
        b.web_files.pop(fid, None)
        return jsonify({"ok": True, "messages": list(sink) or ["…"], "mime": mime})

    def app_hints(b) -> list[str]:
        """Ovoz tanishga yordam: foydalanuvchining ilovalari (ko'p ishlatilganlari oldin)."""
        names: list[str] = []
        try:
            rows = b.apps.all_with_usage() if b and b.apps else []
            rows = sorted(rows, key=lambda r: (r.get("week_avg_sec", 0) + r.get("today_sec", 0)), reverse=True)
            names = [str(r.get("label", "")) for r in rows]
        except Exception:  # noqa: BLE001
            names = []
        for n in ("Telegram", "YouTube", "Instagram", "WhatsApp", "Chrome", "Spotify", "Gmail", "Google Maps"):
            if n not in names:
                names.append(n)
        return [n for n in names if n][:40]

    @bp.post("/stt")
    @auth
    def stt():
        b = bot()
        if b is None or b.router is None:
            return jsonify({"ok": False, "error": "not_ready"}), 503
        d = request.get_json(silent=True)
        raw = (d or {}).get("audio_b64") if isinstance(d, dict) else None
        if not isinstance(raw, str) or not raw or len(raw) > 4_000_000:
            return jsonify({"ok": False, "error": "bad_audio"}), 400
        try:
            audio = base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError):
            return jsonify({"ok": False, "error": "bad_audio"}), 400
        notify_store.touch_device(g.device["id"])
        try:
            text, model = stt_mod.transcribe(b.router.providers, audio, str((d or {}).get("mime") or "audio/wav"),
                                             app_hints(b))
        except stt_mod.SttError as e:
            code = 503 if e.kind == "no_stt" else 400 if e.kind == "bad_audio" else 502
            return jsonify({"ok": False, "error": e.kind}), code
        return jsonify({"ok": True, "text": text, "model": model})

    @bp.post("/live/token")
    @auth
    def live_token():
        """Jonli ovoz sessiyasi: bir martalik token + tayyor setup xabari. Asosiy kalit mijozga chiqmaydi."""
        b = bot()
        if b is None or b.router is None or b.owner_id is None:
            return jsonify({"ok": False, "error": "not_ready"}), 503
        key = live_mod.gemini_key(b.router)
        if not key:
            return jsonify({"ok": False, "error": "no_gemini"}), 503
        model = (b.db.get_setting("live_model") or live_mod.DEFAULT_MODEL).strip()
        try:
            token = live_mod.mint_token(key)
        except Exception as e:  # noqa: BLE001
            return jsonify({"ok": False, "error": str(e)[:40] or "token_failed"}), 502
        notify_store.touch_device(g.device["id"])
        return jsonify({"ok": True, "token": token, "url": live_mod.WS_URL, "model": model,
                        "setup": live_mod.setup_message(model, live_mod.build_instruction(b))})

    @bp.post("/live/tool")
    @auth
    def live_tool():
        b = bot()
        d = request.get_json(silent=True)
        if b is None or not isinstance(d, dict) or not isinstance(d.get("name"), str):
            return jsonify({"ok": False, "error": "bad_request"}), 400
        notify_store.touch_device(g.device["id"])
        return jsonify({"ok": True, **live_mod.run_tool(b, d["name"], d.get("args"))})

    @bp.post("/live/log")
    @auth
    def live_log():
        """Jonli suhbat navbati: xotira, kunlik jurnal va neyronlarga yoziladi (zaxira ham shundan oladi)."""
        b = bot()
        d = request.get_json(silent=True)
        if b is None or b.owner_id is None or not isinstance(d, dict):
            return jsonify({"ok": False, "error": "bad_request"}), 400
        u, a = str(d.get("user") or ""), str(d.get("assistant") or "")
        if not u.strip():
            return jsonify({"ok": True, "saved": False})
        notify_store.touch_device(g.device["id"])
        with lock:
            iid = b.record_live_turn(u, a)
        return jsonify({"ok": True, "saved": iid is not None})

    @bp.get("/ai")
    @auth
    def ai_state():
        b = bot()
        r = b.router if b else None
        prov = []
        if r is not None:
            for x in r.status():
                if x["state"] != "kalit yo'q":
                    prov.append({"name": x["name"], "state": x["state"], "wait": x["wait"]})
        return jsonify({"ok": True, "tier": b.tier() if b else "smart", "providers": prov,
                        "ready": bool(r is not None and r.active_count())})

    @bp.post("/ai")
    @auth
    def ai_set():
        b = bot()
        d = request.get_json(silent=True)
        v = str((d or {}).get("tier", "")).lower() if isinstance(d, dict) else ""
        if b is None or v not in ("smart", "fast"):
            return jsonify({"ok": False, "error": "bad_tier"}), 400
        b.db.set_setting("tier", v)
        return jsonify({"ok": True, "tier": v})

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
