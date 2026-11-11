"""Health server: Render uyg'oq turishi va tashqi nazorat uchun."""
from __future__ import annotations

import hmac
import time
from datetime import datetime

from flask import Flask, jsonify, request

from . import STAGE, STAGE_NAME, __version__
from .config import Config
from .db import Database

START = time.time()


def create_app(cfg: Config, db: Database, router=None, center=None, ticks=None, control=None) -> Flask:
    app = Flask("furqon")
    from .secure.ratelimit import install_security
    install_security(app)
    if center is not None:
        from .notify.api import create_blueprint
        app.register_blueprint(create_blueprint(center.store, cfg.tz))
        from .chat_api import create_blueprint as chat_blueprint
        app.register_blueprint(chat_blueprint(center.store, cfg))
        if control is not None:
            from .control.api import create_blueprint as control_blueprint
            app.register_blueprint(control_blueprint(center.store, control))

    def now_local() -> str:
        return datetime.now(cfg.tz).strftime("%Y-%m-%d %H:%M:%S")

    @app.get("/")
    def index():
        return f"FURQON AI OS v{__version__} (stage {STAGE}: {STAGE_NAME}) ishlayapti", 200

    @app.get("/app")
    def web_app():
        """FURQON veb-interfeysi: kompyuter brauzeri, Windows 8.1 va Telegram Mini App uchun."""
        import os
        path = os.path.join(os.path.dirname(__file__), "web", "app.html")
        with open(path, "rb") as f:
            data = f.read()
        r = app.response_class(data, mimetype="text/html")
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.get("/app/<name>")
    def web_asset(name):
        """Ixtiyoriy rasmlar: web/bg.(jpg|webp|png) fon, web/orb.png markaz nuri, web/logo.png logotip."""
        import os
        if name not in ("bg.jpg", "bg.webp", "bg.png", "bgm.webp", "bgm.jpg", "orb.png", "logo.png", "icon.png"):
            return "", 404
        path = os.path.join(os.path.dirname(__file__), "web", name)
        if not os.path.isfile(path):
            return "", 404
        with open(path, "rb") as f:
            data = f.read()
        r = app.response_class(data, mimetype="image/" + ("jpeg" if name.endswith(".jpg") else name.rsplit(".", 1)[1]))
        r.headers["Cache-Control"] = "public, max-age=3600"
        return r

    @app.get("/health")
    def health():
        db_ok = db.ping()
        body = {
            "ok": db_ok,
            "version": __version__,
            "stage": STAGE,
            "uptime_s": int(time.time() - START),
            "db": db_ok,
            "schema": db.schema_version() if db_ok else None,
            "time": now_local(),
            "tz": cfg.timezone,
            "ai_providers": router.active_count() if router else 0,
            "devices": len(center.store.list_devices()) if center else 0,
            "fcm": bool(center and center.push.configured),
        }
        return jsonify(body), (200 if db_ok else 503)

    @app.get("/tick")
    def tick():
        """Tashqi cron (cron-job.org / GitHub Actions) har daqiqada shu manzilni chaqiradi.
        3-bosqichda bu yerda eslatmalar yuboriladi. Hozir faqat uyg'otadi va yurak urishini yozadi."""
        if cfg.tick_secret:
            given = request.args.get("key", "")
            if not hmac.compare_digest(given, cfg.tick_secret):
                return jsonify({"ok": False, "error": "forbidden"}), 403
        db.set_setting("last_tick", now_local())
        stats = center.dispatcher.tick() if center is not None else {}
        for name, fn in (ticks or {}).items():        # xotira tahlili, rejali xabarlar: Render uxlab qolsa ham ishlaydi
            try:
                stats[name] = fn()
            except Exception:  # noqa: BLE001
                stats[name] = "xato"
        return jsonify({"ok": True, "time": now_local(), "stats": stats}), 200

    return app
