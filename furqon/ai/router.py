"""AI Router: provayderlar zanjiri, avtomatik fallback, cooldown va statistika."""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import requests

from ..logger import mask_secrets
from .providers import Provider, Settings

log = logging.getLogger("furqon.ai")

# Fallback zanjiri: so'ralgan daraja ishlamasa, pastroq darajaga tushadi
TIER_CHAIN = {"smart": ["smart", "fast"], "fast": ["fast"], "vision": ["vision"]}


class AllProvidersFailed(Exception):
    def __init__(self, message: str, attempts: list[str] | None = None):
        super().__init__(message)
        self.attempts = attempts or []


@dataclass
class ChatResult:
    text: str
    provider: str
    model: str
    tier: str
    latency_ms: int
    tokens_in: int | None = None
    tokens_out: int | None = None
    attempts: list[str] = field(default_factory=list)  # muvaffaqiyatsiz urinishlar tavsifi


@dataclass
class _Fail:
    kind: str            # rate_limit | server | timeout | auth | bad_request | not_found | empty | network
    status: int | None
    message: str
    retry_after: float | None = None


class AIRouter:
    def __init__(self, providers: list[Provider], settings: Settings, db=None,
                 session: requests.Session | None = None, clock: Callable[[], float] = time.monotonic):
        self.providers = providers
        self.settings = settings
        self.db = db
        self._s = session or requests.Session()
        self._clock = clock
        self._lock = threading.RLock()
        self._model_block: dict[tuple[str, str], float] = {}   # (provayder, model) -> qachongacha
        self._prov_block: dict[str, float] = {}                # provayder -> qachongacha (kalit xato)
        self._fails: dict[tuple[str, str], int] = {}           # ketma-ket xatolar soni
        self._rr = 0

    # ---------- holat ----------
    def _blocked_for(self, p: Provider, model: str) -> float:
        now = self._clock()
        until = max(self._prov_block.get(p.name, 0.0), self._model_block.get((p.name, model), 0.0))
        return max(0.0, until - now)

    def _block(self, p: Provider, model: str, f: _Fail) -> float:
        n = self._fails.get((p.name, model), 0) + 1
        self._fails[(p.name, model)] = n
        if f.kind == "auth":
            secs = 3600.0
            self._prov_block[p.name] = self._clock() + secs
            return secs
        if f.kind == "rate_limit":
            secs = f.retry_after if f.retry_after else min(30 * 2 ** (n - 1), 900)
            secs = min(max(secs, 5.0), 900.0)
        elif f.kind == "not_found":
            secs = 600.0
        elif f.kind == "bad_request":
            secs = 120.0
        else:  # server, timeout, network, empty
            secs = min(20 * 2 ** (n - 1), 300)
        self._model_block[(p.name, model)] = self._clock() + secs
        return secs

    def _ok(self, p: Provider, model: str) -> None:
        self._fails.pop((p.name, model), None)
        self._model_block.pop((p.name, model), None)

    def status(self) -> list[dict[str, Any]]:
        out = []
        with self._lock:
            for p in self.providers:
                if not p.has_key:
                    out.append({"name": p.name, "state": "kalit yo'q", "wait": 0, "models": p.models})
                    continue
                pw = max(0.0, self._prov_block.get(p.name, 0.0) - self._clock())
                if pw > 0:
                    out.append({"name": p.name, "state": "kalit xato", "wait": int(pw), "models": p.models})
                    continue
                waits = [self._blocked_for(p, m) for m in set(p.models.values())]
                worst = max(waits) if waits else 0.0
                if waits and min(waits) > 0:
                    out.append({"name": p.name, "state": "dam olmoqda", "wait": int(min(waits)), "models": p.models})
                else:
                    out.append({"name": p.name, "state": "ok" if worst == 0 else "qisman", "wait": 0,
                                "models": p.models})
        return out

    def active_count(self) -> int:
        return sum(1 for p in self.providers if p.has_key)

    # ---------- nomzodlar ----------
    def _candidates(self, tier: str) -> list[tuple[Provider, str, str]]:
        chain = TIER_CHAIN.get(tier, ["smart", "fast"])
        order = [p for p in self.providers if p.has_key]
        if self.settings.strategy == "round_robin" and order:
            k = self._rr % len(order)
            self._rr += 1
            order = order[k:] + order[:k]
        out = []
        for t in chain:
            for p in order:
                m = p.model_for(t)
                if m:
                    out.append((p, m, t))
        return out

    # ---------- bitta urinish ----------
    def _attempt(self, p: Provider, model: str, messages: list[dict], max_tokens: int,
                 temperature: float, timeout: float) -> tuple[dict | None, _Fail | None, int]:
        headers = {"Authorization": f"Bearer {p.key}", "Content-Type": "application/json", **p.extra_headers}
        body = {"model": model, "messages": messages, "max_tokens": max(max_tokens, p.min_tokens), "temperature": temperature}
        t0 = self._clock()
        try:
            r = self._s.post(f"{p.base_url}/chat/completions", json=body, headers=headers, timeout=timeout)
        except requests.Timeout:
            return None, _Fail("timeout", None, "vaqt tugadi"), int((self._clock() - t0) * 1000)
        except requests.RequestException as e:
            return None, _Fail("network", None, f"tarmoq: {type(e).__name__}"), int((self._clock() - t0) * 1000)
        ms = int((self._clock() - t0) * 1000)

        if r.status_code == 200:
            try:
                data = r.json()
                text = (data["choices"][0]["message"].get("content") or "").strip()
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                return None, _Fail("empty", 200, "javob formati noto'g'ri"), ms
            if not text:
                return None, _Fail("empty", 200, "bo'sh javob"), ms
            return data, None, ms

        detail = ""
        try:
            j = r.json()
            err = j.get("error", j) if isinstance(j, dict) else j
            detail = (err.get("message") if isinstance(err, dict) else str(err)) or ""
        except ValueError:
            detail = (r.text or "")[:150]
        detail = mask_secrets(str(detail))[:150]

        code = r.status_code
        if code == 429:
            ra = None
            try:
                ra = float(r.headers.get("Retry-After", ""))
            except (TypeError, ValueError):
                pass
            return None, _Fail("rate_limit", code, detail or "limit", ra), ms
        if code in (401, 403):
            return None, _Fail("auth", code, detail or "kalit rad etildi"), ms
        if code in (404, 410):
            return None, _Fail("not_found", code, detail or "model topilmadi"), ms
        if code in (400, 413, 422):
            return None, _Fail("bad_request", code, detail or "so'rov rad etildi"), ms
        return None, _Fail("server", code, detail or f"HTTP {code}"), ms

    # ---------- asosiy chaqiruv ----------
    def chat(self, messages: list[dict], tier: str = "smart", max_tokens: int = 800,
             temperature: float = 0.6) -> ChatResult:
        start = self._clock()
        deadline = start + self.settings.budget_seconds
        failures: list[str] = []
        tried = 0

        with self._lock:
            cands = self._candidates(tier)
        if not cands:
            raise AllProvidersFailed(f"'{tier}' darajasi uchun kaliti bor va mos modelli provayder yo'q "
                                     f"(.env va providers.yaml ni tekshiring).")

        def run(p: Provider, model: str, t: str) -> ChatResult | None:
            nonlocal tried
            remaining = deadline - self._clock()
            if remaining < 2.0:
                return None
            tried += 1
            data, fail, ms = self._attempt(p, model, messages, max_tokens, temperature,
                                           timeout=min(p.timeout, remaining))
            with self._lock:
                if fail is None:
                    self._ok(p, model)
                else:
                    wait = self._block(p, model, fail)
            usage = (data or {}).get("usage") or {}
            if self.db is not None:
                try:
                    self.db.add_ai_call(p.name, model, t, fail is None, fail.status if fail else 200, ms,
                                        usage.get("prompt_tokens"), usage.get("completion_tokens"),
                                        f"{fail.kind}: {fail.message}" if fail else "")
                except Exception:  # noqa: BLE001
                    log.exception("ai_calls yozilmadi")
            if fail is not None:
                failures.append(f"{p.name}/{model}: {fail.kind}")
                log.warning("AI xato %s/%s: %s (%s), %ds kutiladi", p.name, model, fail.kind, fail.message, wait)
                return None
            text = data["choices"][0]["message"]["content"].strip()
            return ChatResult(text=text, provider=p.name, model=model, tier=t, latency_ms=ms,
                              tokens_in=usage.get("prompt_tokens"), tokens_out=usage.get("completion_tokens"),
                              attempts=list(failures))

        # 1) cooldown'da bo'lmaganlar
        for p, model, t in cands:
            if tried >= self.settings.max_attempts:
                break
            with self._lock:
                if self._blocked_for(p, model) > 0:
                    continue
            res = run(p, model, t)
            if res:
                return res

        # 2) hech narsa sinalmagan bo'lsa (hammasi cooldown'da), eng yaqin ochiladiganini bir marta sinaymiz
        if tried == 0:
            with self._lock:
                p, model, t = min(cands, key=lambda c: self._blocked_for(c[0], c[1]))
            res = run(p, model, t)
            if res:
                return res

        raise AllProvidersFailed(
            "Hamma AI provayderlari javob bermadi: " + (", ".join(failures) or "vaqt tugadi"), failures)
