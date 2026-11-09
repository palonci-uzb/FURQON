"""Imzolangan HTTP klient: Render bepul tarifidagi 'uyqu'dan uyg'onishni (30-60 s) kutadi, xatoda qayta urinadi,
ketma-ket xatolardan keyin qisqa vaqtga to'xtaydi (circuit breaker) - shunda FURQON osilib qolmaydi."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from . import signing


@dataclass
class Result:
    ok: bool
    status: int = 0
    data: dict = field(default_factory=dict)
    error: str = ""
    retryable: bool = False


class BridgeClient:
    def __init__(self, base_url: str, key: str, user: str | int, session=None, timeout: tuple = (6, 50),
                 breaker_after: int = 4, breaker_pause: float = 120.0, clock=time.time):
        self.base = base_url.rstrip("/")
        self.key = key
        self.user = str(user)
        self.timeout = timeout
        self.breaker_after, self.breaker_pause = breaker_after, breaker_pause
        self._clock = clock
        self._fails = 0
        self._open_until = 0.0
        if session is None:
            import requests
            session = requests.Session()
        self.session = session

    @property
    def configured(self) -> bool:
        return bool(self.base and self.key and len(self.key) >= signing.MIN_KEY_LEN and self.user)

    def breaker_open(self) -> bool:
        return self._clock() < self._open_until

    def _record(self, ok: bool) -> None:
        if ok:
            self._fails = 0
            return
        self._fails += 1
        if self._fails >= self.breaker_after:
            self._open_until = self._clock() + self.breaker_pause
            self._fails = 0

    def request(self, method: str, path: str, payload: Any = None) -> Result:
        """path: '/api/furqon/ping' kabi (so'rov satri bilan, imzoga kiradi)."""
        if not self.configured:
            return Result(False, 0, error="ulanish sozlanmagan (URL/kalit/foydalanuvchi)")
        if self.breaker_open():
            return Result(False, 0, error="vaqtincha to'xtatilgan (ketma-ket xatolar)", retryable=True)
        body = b"" if payload is None else json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        headers = signing.sign_headers(self.key, self.user, method, path, body, now=self._clock())
        if body:
            headers["Content-Type"] = "application/json; charset=utf-8"
        try:
            r = self.session.request(method.upper(), self.base + path, data=body or None, headers=headers,
                                     timeout=self.timeout)
        except Exception as e:  # noqa: BLE001  (tarmoq, timeout, DNS)
            self._record(False)
            return Result(False, 0, error=f"tarmoq: {type(e).__name__}", retryable=True)
        try:
            data = r.json()
            if not isinstance(data, dict):
                data = {"value": data}
        except Exception:  # noqa: BLE001
            data = {}
        if 200 <= r.status_code < 300:
            self._record(True)
            return Result(True, r.status_code, data)
        retry = r.status_code in (408, 425, 429) or r.status_code >= 500
        if retry:
            self._record(False)
        err = str(data.get("error") or data.get("message") or f"HTTP {r.status_code}")[:160]
        if r.status_code in (401, 403):
            err += " (kalit yoki ruxsat noto'g'ri - ikki tomondagi FURQON_BRIDGE_KEY bir xilmi?)"
        if r.status_code == 404:
            err += " (loyihada ko'prik o'rnatilmagan bo'lishi mumkin)"
        return Result(False, r.status_code, data, err, retryable=retry)
