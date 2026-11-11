"""So'rov cheklovi va xavfsizlik sarlavhalari (Flask)."""
from __future__ import annotations

import hashlib
import threading
import time

from flask import Flask, jsonify, request


class RateLimiter:
    """Oddiy token-bucket: key bo'yicha daqiqada `per_min` ta, ko'pi bilan `burst` ta ketma-ket."""

    def __init__(self, per_min: int, burst: int | None = None, clock=time.monotonic):
        self.rate = per_min / 60.0
        self.burst = float(burst if burst is not None else max(1, per_min))
        self.clock = clock
        self._b: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int]:
        """(ruxsat, kutish soniyasi)."""
        now = self.clock()
        with self._lock:
            tokens, last = self._b.get(key, (self.burst, now))
            tokens = min(self.burst, tokens + (now - last) * self.rate)
            if tokens >= 1.0:
                self._b[key] = (tokens - 1.0, now)
                ok, wait = True, 0
            else:
                self._b[key] = (tokens, now)
                ok, wait = False, int((1.0 - tokens) / self.rate) + 1 if self.rate > 0 else 60
            if len(self._b) > 5000:                      # eski kalitlarni tozalash
                cut = now - 600
                self._b = {k: v for k, v in self._b.items() if v[1] >= cut}
            return ok, wait


def client_key(req) -> str:
    auth = req.headers.get("Authorization", "")
    if auth.startswith("Bearer ") and len(auth) > 14:
        return "t:" + hashlib.sha256(auth[7:].encode()).hexdigest()[:16]
    fwd = req.headers.get("X-Forwarded-For", "")
    return "ip:" + (fwd.split(",")[0].strip() if fwd else (req.remote_addr or "?"))


def install_security(app: Flask, general_per_min: int = 240, register_per_min: int = 10, chat_per_min: int = 40) -> None:
    """Hamma /api/ va /tick so'rovlariga cheklov, hamma javobga xavfsizlik sarlavhalari."""
    app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
    gen = RateLimiter(general_per_min, general_per_min)
    reg = RateLimiter(register_per_min, 20)
    chat = RateLimiter(chat_per_min, 10)
    app.config["RATE_LIMITERS"] = {"general": gen, "register": reg, "chat": chat}

    @app.before_request
    def _limit():
        p = request.path
        if not (p.startswith("/api/") or p == "/tick"):
            return None
        key = client_key(request)
        lim = reg if p.endswith("/register") else (chat if p.endswith("/chat") else gen)
        ok, wait = lim.allow(key + (":reg" if lim is reg else ":chat" if lim is chat else ""))
        if not ok:
            r = jsonify({"ok": False, "error": "rate_limited"})
            r.status_code = 429
            r.headers["Retry-After"] = str(wait)
            return r
        return None

    @app.after_request
    def _headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        if request.path == "/app" or request.path.startswith("/app/"):
            # Telegram Mini App (Telegram Web/Desktop iframe) uchun faqat Telegram ramkaga olishi mumkin
            resp.headers.setdefault("Content-Security-Policy",
                                    "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org https://telegram.org")
        else:
            resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp
