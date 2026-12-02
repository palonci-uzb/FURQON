"""Qurilma amallari: FAQAT shu ro'yxatdagi amallar bajariladi. Har biri qat'iy tekshiriladi.
Ro'yxatda bo'lmagan hech narsa (tarmoqdan, AI javobidan, fayldan) telefonga yetib bormaydi."""
from __future__ import annotations

import re
from urllib.parse import urlparse

UI_ACTIONS = ("ui_snapshot", "ui_click", "ui_type", "ui_scroll", "ui_tap", "ui_swipe", "volume", "flashlight", "battery")     # ekranni o'qish/bosish: FAQAT ishonch oynasida
ACTIONS = ("open_app", "open_url", "open_maps", "show_message", "status", "screenshot", "home", "back") + UI_ACTIONS
TRUST_ONLY = UI_ACTIONS
ALWAYS_CONFIRM = ("screenshot",)          # slash buyrug'ida ham tasdiq so'raladi (ekran mazmuni maxfiy)
LABEL = {
    "open_app": "ilovani ochish", "open_url": "havolani ochish", "open_maps": "xaritada ochish",
    "show_message": "xabar ko'rsatish", "status": "holat so'rash", "screenshot": "ekran rasmi",
    "home": "bosh ekranga qaytish", "back": "orqaga", "ui_snapshot": "ekranni o'qish", "ui_click": "ekranda bosish",
    "ui_type": "matn yozish", "ui_scroll": "aylantirish", "ui_tap": "nuqtaga bosish", "ui_swipe": "surish",
    "volume": "ovoz balandligi", "flashlight": "chiroq", "battery": "batareya holati",
}
_APP_RE = re.compile(r"^[\w .'\-]{1,40}$", re.UNICODE)


class BadParams(ValueError):
    pass


def _clip(s, n: int) -> str:
    return " ".join(str(s if s is not None else "").split())[:n]


def validate(action: str, params: dict | None) -> dict:
    """Tozalangan params qaytaradi yoki BadParams. Bo'lmagan amal ham BadParams."""
    if action not in ACTIONS:
        raise BadParams("noma'lum amal")
    p = params if isinstance(params, dict) else {}
    if action == "open_app":
        app = _clip(p.get("app"), 200)
        if not app or len(app) > 40 or not _APP_RE.match(app):
            raise BadParams("ilova nomi noto'g'ri")
        return {"app": app}
    if action == "open_url":
        url = str(p.get("url") or "").strip()
        u = urlparse(url)
        if len(url) > 300 or u.scheme != "https" or "." not in (u.hostname or "") or u.username or u.password:
            raise BadParams("faqat https:// havola (300 belgigacha, loginsiz)")
        if any(c in url for c in " \r\n\t\x00"):
            raise BadParams("havolada bo'shliq/boshqaruv belgisi bor")
        return {"url": url}
    if action == "open_maps":
        q = _clip(p.get("query"), 100)
        lat, lng = p.get("lat"), p.get("lng")
        if lat is not None or lng is not None:
            try:
                lat, lng = float(lat), float(lng)
            except (TypeError, ValueError):
                raise BadParams("koordinata noto'g'ri") from None
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                raise BadParams("koordinata diapazondan tashqarida")
            return {"lat": round(lat, 6), "lng": round(lng, 6), "query": q}
        if not q:
            raise BadParams("manzil yoki koordinata kerak")
        return {"query": q}
    if action == "show_message":
        t = _clip(p.get("text"), 200)
        if not t:
            raise BadParams("matn bo'sh")
        return {"text": t}
    if action == "ui_click":
        idx, txt = p.get("index"), _clip(p.get("text"), 60)
        if isinstance(idx, bool) or not (idx is None or (isinstance(idx, int) and 0 <= idx < 200)):
            raise BadParams("index 0-199")
        if idx is None and not txt:
            raise BadParams("index yoki matn kerak")
        return {"index": idx if idx is not None else -1, "text": txt}
    if action == "ui_type":
        t = _clip(p.get("text"), 200)
        if not t:
            raise BadParams("matn bo'sh")
        return {"text": t, "submit": bool(p.get("submit"))}
    if action in ("ui_tap", "ui_swipe"):
        keys = ("x", "y") if action == "ui_tap" else ("x1", "y1", "x2", "y2")
        out = {}
        for k in keys:
            v = p.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 10000:
                raise BadParams(f"{k}: 0-10000 son")
            out[k] = int(v)
        return out
    if action == "volume":
        v = p.get("level")
        if v is None:
            return {"level": -1}
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100:
            raise BadParams("level 0-100")
        return {"level": int(v)}
    if action == "flashlight":
        return {"on": bool(p.get("on", True))}
    if action == "ui_scroll":
        d = str(p.get("dir") or "down").lower()
        if d not in ("up", "down"):
            raise BadParams("dir: up yoki down")
        return {"dir": d}
    return {}


def describe(action: str, params: dict) -> str:
    if action == "open_app":
        return f"«{params.get('app')}» ilovasini ochish"
    if action == "open_url":
        return f"havolani ochish: {params.get('url')}"
    if action == "open_maps":
        return f"xaritada ochish: {params.get('query') or str(params.get('lat')) + ', ' + str(params.get('lng'))}"
    if action == "show_message":
        return f"xabar ko'rsatish: «{params.get('text')}»"
    if action == "ui_click":
        return f"bosish: {params.get('text') or '#' + str(params.get('index'))}"
    if action == "ui_type":
        return f"yozish: «{params.get('text')}»"
    return LABEL.get(action, action)
