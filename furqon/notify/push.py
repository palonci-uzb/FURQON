"""Push yuborish: Firebase Cloud Messaging (HTTP v1). Faqat 'data' xabarlari yuboriladi:
ilovaning o'zi bildirishnomani chizadi, shuning uchun ilova yopiq bo'lsa ham ishlaydi."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Callable

import requests

log = logging.getLogger("furqon.push")

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"


@dataclass
class PushResult:
    ok: bool
    retryable: bool = False
    invalid_token: bool = False
    error: str = ""


class NullPush:
    """FCM sozlanmagan paytda: hech narsa yubormaydi."""
    configured = False

    def send(self, token: str, data: dict[str, str], high: bool = True) -> PushResult:
        return PushResult(False, retryable=False, error="FCM sozlanmagan")


class FCMPush:
    def __init__(self, project_id: str, token_provider: Callable[[], str],
                 session: requests.Session | None = None):
        self.project_id = project_id
        self._token_provider = token_provider
        self._s = session or requests.Session()
        self.configured = bool(project_id)

    # ---- sozlash ----
    @classmethod
    def from_env(cls, environ: dict | None = None) -> "FCMPush | NullPush":
        env = environ if environ is not None else os.environ
        raw = (env.get("FCM_SERVICE_ACCOUNT_JSON") or "").strip()
        if not raw:
            return NullPush()
        try:
            info = json.loads(raw) if raw.startswith("{") else json.loads(open(raw, encoding="utf-8").read())
        except (ValueError, OSError) as e:
            log.error("FCM_SERVICE_ACCOUNT_JSON o'qilmadi: %s", type(e).__name__)
            return NullPush()
        project = (env.get("FCM_PROJECT_ID") or info.get("project_id") or "").strip()
        if not project:
            log.error("FCM: project_id topilmadi")
            return NullPush()
        try:
            from google.auth.transport.requests import Request
            from google.oauth2 import service_account
        except ImportError:
            log.error("FCM uchun 'google-auth' kerak: pip install google-auth")
            return NullPush()
        creds = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])

        def provider() -> str:
            if not creds.valid:
                creds.refresh(Request())
            return creds.token

        log.info("FCM tayyor (project: %s)", project)
        return cls(project, provider)

    # ---- yuborish ----
    def send(self, token: str, data: dict[str, str], high: bool = True) -> PushResult:
        body = {"message": {
            "token": token,
            "data": {str(k): str(v) for k, v in data.items()},   # FCM data qiymatlari faqat string
            "android": {"priority": "HIGH" if high else "NORMAL", "ttl": "3600s"},
        }}
        try:
            access = self._token_provider()
            r = self._s.post(
                f"https://fcm.googleapis.com/v1/projects/{self.project_id}/messages:send",
                json=body, headers={"Authorization": f"Bearer {access}"}, timeout=15)
        except requests.RequestException as e:
            return PushResult(False, retryable=True, error=f"tarmoq: {type(e).__name__}")
        except Exception as e:  # noqa: BLE001  (auth xatolari)
            return PushResult(False, retryable=True, error=f"auth: {type(e).__name__}")

        if r.status_code == 200:
            return PushResult(True)
        status, msg = "", ""
        try:
            err = r.json().get("error", {})
            status, msg = err.get("status", ""), err.get("message", "")
            for d in err.get("details", []) or []:
                if d.get("errorCode"):
                    status = d["errorCode"]
        except (ValueError, AttributeError):
            pass
        if r.status_code == 404 or status == "UNREGISTERED":
            return PushResult(False, invalid_token=True, error="token eskirgan (UNREGISTERED)")
        if r.status_code == 400 and status in ("INVALID_ARGUMENT",) and "token" in msg.lower():
            return PushResult(False, invalid_token=True, error="token noto'g'ri")
        if r.status_code in (401, 403):
            return PushResult(False, retryable=False, error=f"FCM ruxsat xatosi ({r.status_code}): {status}")
        retry = r.status_code in (429, 500, 502, 503, 504)
        return PushResult(False, retryable=retry, error=f"FCM {r.status_code} {status}".strip())
