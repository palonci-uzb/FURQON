"""FURQON <-> loyiha ko'prigi uchun so'rov imzosi (HMAC-SHA256). Faqat standart kutubxona.

MUHIM: bu fayl FURQON'da (furqon/connectors/signing.py) va har bir loyiha ko'prigida (furqon_signing.py)
BIR XIL nusxa. Sinov (test_stage7) ikkalasi aynan bir xilligini tekshiradi.

Imzolanadigan matn:   ts.nonce.user.METHOD.path_va_query.sha256(tana)
Sarlavhalar:          X-Furqon-Ts, X-Furqon-Nonce, X-Furqon-User, X-Furqon-Sig
Himoya: tana va yo'l o'zgartirilsa imzo buziladi, ts +-300 s dan eski so'rov rad etiladi,
        bir nonce ikki marta qabul qilinmaydi (replay), taqqoslash vaqt bo'yicha doimiy (compare_digest).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

SKEW = 300
H_TS, H_NONCE, H_USER, H_SIG = "X-Furqon-Ts", "X-Furqon-Nonce", "X-Furqon-User", "X-Furqon-Sig"
MIN_KEY_LEN = 24


def canonical(ts: str, nonce: str, user: str, method: str, path: str, body: bytes) -> bytes:
    return ".".join([ts, nonce, user, method.upper(), path, hashlib.sha256(body or b"").hexdigest()]).encode()


def sign_headers(key: str, user: str | int, method: str, path: str, body: bytes = b"",
                 now: float | None = None, nonce: str | None = None) -> dict[str, str]:
    ts = str(int(now if now is not None else time.time()))
    nonce = nonce or secrets.token_hex(12)
    sig = hmac.new(key.encode(), canonical(ts, nonce, str(user), method, path, body), hashlib.sha256).hexdigest()
    return {H_TS: ts, H_NONCE: nonce, H_USER: str(user), H_SIG: sig}


class NonceCache:
    """Ko'rilgan nonce'lar (xotirada, SKEW dan keyin o'chadi)."""

    def __init__(self, ttl: int = SKEW * 2, limit: int = 5000):
        self._seen: dict[str, float] = {}
        self._ttl, self._limit = ttl, limit
        self._lock = threading.Lock()

    def check_and_add(self, nonce: str, now: float) -> bool:
        with self._lock:
            if len(self._seen) > 200:
                self._seen = {k: t for k, t in self._seen.items() if now - t < self._ttl}
            if len(self._seen) >= self._limit:
                return False  # xavfsiz tomonga: juda ko'p so'rov
            if nonce in self._seen:
                return False
            self._seen[nonce] = now
            return True


def verify(key: str, headers, method: str, path: str, body: bytes, cache: NonceCache | None = None,
           now: float | None = None) -> tuple[bool, str, str]:
    """(ok, sabab, user). `headers` — .get(name) bor har qanday ob'ekt. Sabab foydalanuvchiga EMAS, logga."""
    if not key or len(key) < MIN_KEY_LEN:
        return False, "kalit sozlanmagan yoki juda qisqa", ""
    get = lambda n: (headers.get(n) or headers.get(n.lower()) or "").strip()  # noqa: E731
    ts, nonce, user, sig = get(H_TS), get(H_NONCE), get(H_USER), get(H_SIG)
    if not (ts and nonce and user and sig):
        return False, "sarlavhalar yetishmaydi", ""
    if len(nonce) < 8 or len(nonce) > 64:
        return False, "nonce noto'g'ri", ""
    t = now if now is not None else time.time()
    try:
        if abs(t - int(ts)) > SKEW:
            return False, "vaqt tamg'asi eskirgan", ""
    except ValueError:
        return False, "ts noto'g'ri", ""
    want = hmac.new(key.encode(), canonical(ts, nonce, user, method, path, body), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(want, sig):
        return False, "imzo mos kelmadi", ""
    if cache is not None and not cache.check_and_add(nonce, t):
        return False, "takroriy so'rov (replay)", ""
    return True, "", user
